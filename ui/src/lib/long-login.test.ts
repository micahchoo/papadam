/** A login that lasts longer than one access token, against a server that takes each refresh token once. */
import 'fake-indexeddb/auto';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { fakeCaches } from '../../tests/mocks/caches';
import type { AxiosResponse, InternalAxiosRequestConfig } from 'axios';

const goneTo = vi.fn();
const reload = vi.fn();
let address = 'http://test/';
vi.stubGlobal('location', {
	set href(to: string) {
		goneTo(to);
	},
	get href() {
		return address;
	},
	get pathname() {
		return new URL(address).pathname;
	},
	get search() {
		return new URL(address).search;
	},
	origin: 'http://test',
	reload
});
const phone = fakeCaches();
vi.stubGlobal('caches', phone);
const KEPT = '/api/v1/annotate/search/r1/';

// ── The server ────────────────────────────────────────────────────────────────

let made = 0;
let good: Set<string>; // access tokens that did not end yet
let unused: Set<string>; // refresh tokens that nobody used yet
let asked: string[];
let network: boolean;
/** What happens at the server just before it answers a refresh */
let meanwhile: (() => void | Promise<void>) | null;

function pair(user = 'ann') {
	const token = () => `x.${btoa(JSON.stringify({ user_id: user, n: ++made }))}.y`;
	const tokens = { access: token(), refresh: token() };
	good.add(tokens.access);
	unused.add(tokens.refresh);
	return tokens;
}

async function serve(url: string, bearer: string, sent: unknown): Promise<[number, unknown]> {
	const path = new URL(url, 'http://test').pathname;
	asked.push(path);
	await new Promise((resolve) => setTimeout(resolve, 5));
	if (!network) throw new Error('no network');
	if (path === '/auth/jwt/create/')
		return [200, pair((JSON.parse(String(sent)) as { username: string }).username)];
	if (path === '/api/v1/card-login/')
		return [200, pair((JSON.parse(String(sent)) as { secret: string }).secret)];
	if (path === '/auth/jwt/refresh/') {
		const { refresh } = JSON.parse(String(sent)) as { refresh: string };
		const taken = unused.delete(refresh);
		const { user_id } = JSON.parse(atob(refresh.split('.')[1] ?? '')) as { user_id: string };
		const answer = taken ? pair(user_id) : { detail: 'Token is blacklisted' };
		await meanwhile?.();
		return [taken ? 200 : 401, answer];
	}
	// A bad token is refused also where a visitor may look
	if (!bearer && path.startsWith('/api/v1/receipt/')) return [200, { name: 'The flood' }];
	return good.has(bearer.replace('Bearer ', '')) ? [200, { username: 'ann' }] : [401, {}];
}

vi.stubGlobal('fetch', async (url: string | URL, init: RequestInit = {}) => {
	const bearer = new Headers(init.headers).get('Authorization') ?? '';
	const [status, data] = await serve(String(url), bearer, init.body);
	return new Response(JSON.stringify(data), { status });
});

/** Each page of the browser has its own copy of the app, and shares the storage */
async function openPage() {
	vi.resetModules();
	const { default: axios, AxiosError } = await import('axios');
	axios.defaults.adapter = async (config: InternalAxiosRequestConfig) => {
		const bearer = config.headers.get('Authorization');
		const answer = await serve(
			config.url ?? '',
			typeof bearer === 'string' ? bearer : '',
			config.data
		).catch(() => Promise.reject(new AxiosError('Network Error', 'ERR_NETWORK', config)));
		const [status, data] = answer;
		const response = { status, data, config, headers: {}, statusText: '' } as AxiosResponse;
		if (status >= 400) throw new AxiosError('no', undefined, config, null, response);
		return response;
	};
	return {
		...(await import('#lib/api.ts')),
		...(await import('#lib/outbox.ts')),
		...(await import('#lib/kept-lock.ts'))
	};
}
type Page = Awaited<ReturnType<typeof openPage>>;

/** The service worker has no localStorage */
async function inTheWorker(work: (worker: Page) => Promise<unknown>): Promise<void> {
	const worker = await openPage();
	const storage = localStorage;
	vi.stubGlobal('localStorage', undefined);
	try {
		await work(worker);
	} finally {
		vi.stubGlobal('localStorage', storage);
	}
}

/** navigator.locks, which jsdom does not have */
function takeTurns() {
	const last = new Map<string, Promise<unknown>>();
	return {
		request: (name: string, work: () => Promise<unknown>) => {
			const turn = (last.get(name) ?? Promise.resolve()).then(work, work);
			last.set(name, turn);
			return turn;
		}
	};
}

const anHourLater = (): void => good.clear();
const refreshes = (): number => asked.filter((path) => path === '/auth/jwt/refresh/').length;
const note = (text: string): FormData => {
	const form = new FormData();
	form.append('uuid', text);
	form.append('annotation_text', text);
	return form;
};

afterEach(() => void Reflect.deleteProperty(navigator, 'locks'));

let page: Page;
beforeEach(async () => {
	good = new Set();
	unused = new Set();
	network = true;
	meanwhile = null;
	address = 'http://test/';
	asked = [];
	localStorage.clear();
	page = await openPage();
	await page.clearSession();
	await page.startSession('ann', 'secret');
	asked = [];
	await (await page.keptOfPerson()).put(KEPT, new Response('a private note'));
	phone.of('api-cache').set('/auth/users/me/', new Response('ann'));
	goneTo.mockClear();
	reload.mockClear();
});

const stillLoggedIn = (): void => {
	expect(goneTo).not.toHaveBeenCalled();
	expect(phone.of('api-cache').size).toBeGreaterThan(0);
};

describe('a long login', () => {
	it('goes on hour after hour, and keeps what is on the device', async () => {
		for (const hour of [1, 2, 3]) {
			anHourLater();
			expect((await page.auth.me()).status, `hour ${hour}`).toBe(200);
		}
		expect(refreshes()).toBe(3);
		stillLoggedIn();
	});

	it('asks for one new token when several requests come back at once', async () => {
		anHourLater();
		const answers = await Promise.all([1, 2, 3, 4, 5].map(() => page.auth.me()));
		expect(answers.map((a) => a.status)).toEqual([200, 200, 200, 200, 200]);
		expect(refreshes()).toBe(1);
		stillLoggedIn();
	});

	it.each([
		['with locks', true],
		['in a browser without locks', false]
	])('goes on when two pages need a new token at the same moment, %s', async (_, locks) => {
		if (locks)
			Object.defineProperty(navigator, 'locks', { value: takeTurns(), configurable: true });
		const other = await openPage();
		for (const hour of [1, 2]) {
			anHourLater();
			const answers = await Promise.all([page.auth.me(), other.auth.me()]);
			expect(
				answers.map((a) => a.status),
				`hour ${hour}`
			).toEqual([200, 200]);
		}
		if (locks) expect(refreshes()).toBe(2);
		stillLoggedIn();
	});

	it('goes on after the service worker renewed it, also when that token ended too', async () => {
		for (const alsoEnded of [false, true]) {
			await page.putInOutbox('note', 'http://test/api/v1/annotate/', note(`n${alsoEnded}`));
			anHourLater();
			await inTheWorker((worker) => worker.sendWaiting());
			expect(await page.waitingThings()).toEqual([]);
			if (alsoEnded) anHourLater();
			expect((await page.auth.me()).status).toBe(200);
		}
		stillLoggedIn();
	});

	it('the service worker goes on after a page renewed it', async () => {
		anHourLater();
		await page.auth.me();
		await page.putInOutbox('note', 'http://test/api/v1/annotate/', note('n'));
		anHourLater();
		await inTheWorker((worker) => worker.sendWaiting());
		expect(await page.waitingThings()).toEqual([]);
	});
});

describe('the end of a login', () => {
	it('comes when the server refuses, and then nobody is logged in', async () => {
		anHourLater();
		unused.clear();
		await expect(page.auth.me()).rejects.toThrow();
		expect(goneTo).toHaveBeenCalled();
		expect(phone.of('api-cache').size).toBe(0);
		expect(localStorage.getItem('refresh_token')).toBeNull();
	});

	it('comes when the server refuses even its new tokens', async () => {
		anHourLater();
		meanwhile = anHourLater;
		await expect(page.auth.me()).rejects.toThrow();
		expect(goneTo).toHaveBeenCalledOnce();
	});

	it('does not come without a network', async () => {
		anHourLater();
		meanwhile = () => {
			throw new Error('gone');
		};
		await expect(page.auth.me()).rejects.toThrow();
		network = false;
		await expect(page.auth.me()).rejects.toThrow();
		stillLoggedIn();
	});

	it('stays the end when a new token arrives after it', async () => {
		anHourLater();
		meanwhile = () => page.clearSession();
		await expect(page.auth.me()).rejects.toThrow();
		expect(localStorage.getItem('access_token')).toBeNull();
		meanwhile = null;
		await expect(page.putInOutbox('note', '/api/v1/annotate/', note('n'))).rejects.toThrow();
	});

	it('does not leave the login of the last person to the next one', async () => {
		await page.saveTokens(pair('ben').access, pair('ben').refresh); // the page is still of ann
		anHourLater();
		await page.auth.me();
		expect(atob((localStorage.getItem('access_token') ?? '').split('.')[1] ?? '')).toContain('ann');
	});
});

describe('a link that a person opens after their login ended', () => {
	const toLogin = (next: string) => `/auth/login?next=${encodeURIComponent(next)}`;
	const open = (path: string): void => {
		address = `http://test${path}`;
		anHourLater();
		unused.clear();
	};

	it.each([
		'/receipt/k',
		'/guest/k',
		'/take-back/k',
		'/join/k',
		'/numbers/k',
		'/groups/1',
		'/groups/1/media/r1?part=notes',
		'/exhibits/e1'
	])('opens %s again, as a visitor sees it', async (path) => {
		open(path);
		await Promise.allSettled([page.auth.me(), page.receipts.get('k')]);
		await expect(page.auth.me()).rejects.toThrow(); // still from the old page
		expect(reload).toHaveBeenCalledOnce();
		expect(goneTo).not.toHaveBeenCalled();
		expect(await page.personHere()).toBeNull();
		expect(phone.of('api-cache').size).toBe(0);

		page = await openPage();
		expect((await page.receipts.get('k')).data).toEqual({ name: 'The flood' });
		expect(goneTo).not.toHaveBeenCalled();
	});

	it('goes to the login page, and back afterwards, when a visitor may not see it', async () => {
		open('/groups/1/media/r1?part=notes');
		await expect(page.archive.get('r1')).rejects.toThrow();
		page = await openPage(); // it opened again
		await expect(page.archive.get('r1')).rejects.toThrow();
		expect(reload).toHaveBeenCalledOnce();
		expect(goneTo).toHaveBeenCalledWith(toLogin('/groups/1/media/r1?part=notes'));
	});

	it.each(['/', '/me/files', '/groups/1/choose', '/exhibits/e1/edit'])(
		'goes to the login page from %s, which is no such link',
		async (path) => {
			open(path);
			await expect(page.auth.me()).rejects.toThrow();
			expect(goneTo).toHaveBeenCalledWith(toLogin(path));
			expect(reload).not.toHaveBeenCalled();
		}
	);

	it('stays with the login of somebody who came meanwhile', async () => {
		open('/receipt/k');
		meanwhile = async () => {
			meanwhile = null;
			await page.startSession('ben', 'x');
		};
		await expect(page.receipts.get('k')).rejects.toThrow();
		expect(reload).not.toHaveBeenCalled();
		expect(await page.personHere()).toBe('ben');
	});

	it('stays logged in when there is no network', async () => {
		open('/receipt/k');
		network = false;
		await expect(page.receipts.get('k')).rejects.toThrow();
		expect(reload).not.toHaveBeenCalled();
		expect(await page.personHere()).toBe('ann');
	});
});

describe('a request of the person before, refused after somebody else came', () => {
	const now = () => page.ownerOf(localStorage.getItem('access_token') ?? undefined);
	const benIsHere = async (): Promise<void> => {
		expect(goneTo).not.toHaveBeenCalled();
		expect(now()).toBe('ben');
		expect(await page.personHere()).toBe('ben');
		expect((await page.auth.me()).status).toBe(200);
	};

	it.each([
		['a password', () => page.startSession('ben', 'x')],
		['a card', () => page.startCardSession('ben')]
	])(
		'does not end the login with %s, and is not sent again as the new person',
		async (_, login) => {
			anHourLater();
			const late = page.auth.me();
			const [answer] = await Promise.allSettled([late, login()]);
			expect(answer.status).toBe('rejected');
			await benIsHere();
		}
	);

	it('does not end it when the refresh is refused, or answered, after the login', async () => {
		for (const refuse of [true, false]) {
			await page.startSession('ann', 'x');
			anHourLater();
			if (refuse) unused.clear();
			meanwhile = async () => {
				meanwhile = null;
				await page.startSession('ben', 'x');
			};
			await expect(page.auth.me(), String(refuse)).rejects.toThrow();
			await benIsHere();
		}
	});

	it.each(['with the old token', 'without a token'])(
		'does not end it when it is refused while the card is read, %s',
		async (how) => {
			address = 'http://test/auth/card';
			anHourLater();
			unused.clear();
			if (how === 'without a token') await page.loseSession();
			const late = page.auth.me();
			if (how === 'with the old token') meanwhile = () => page.loseSession();
			await expect(late).rejects.toThrow();
			expect(goneTo).not.toHaveBeenCalled();
			meanwhile = null;
			await page.startCardSession('ben');
			await benIsHere();
		}
	);

	it('still opens the login page when the person has logged out in another page', async () => {
		anHourLater();
		meanwhile = () => page.clearSession();
		await expect(page.auth.me()).rejects.toThrow();
		expect(goneTo).toHaveBeenCalled();
	});
});

describe('what a person keeps on the phone', () => {
	/** What a person can open: in the page, and through the service worker */
	async function opens(): Promise<(string | undefined)[]> {
		const seen = [await (await page.openKept(KEPT))?.text()];
		await inTheWorker(async (worker) => seen.push(await (await worker.openKept(KEPT))?.text()));
		return seen;
	}
	const open = ['a private note', 'a private note'];
	const closed = [undefined, undefined];
	const here = (): boolean => phone.of(page.KEPT_CACHE).size > 0;
	async function lose(): Promise<void> {
		anHourLater();
		unused.clear();
		await expect(page.auth.me()).rejects.toThrow();
	}

	it('opens without a network, also when the login expired long ago', async () => {
		anHourLater();
		unused.clear();
		network = false;
		await expect(page.auth.me()).rejects.toThrow();
		expect(await opens()).toEqual(open);
		expect(await page.keptWaits()).toBe(false);
	});

	it.each(['a password', 'a card'])(
		'is locked when the login is lost, and opens when they come back with %s',
		async (way) => {
			await lose();
			expect(await opens()).toEqual(closed);
			expect(await page.keptWaits()).toBe(true);
			await (way === 'a card' ? page.startCardSession('ann') : page.startSession('ann', 'x'));
			expect(await opens()).toEqual(open);
			expect(await page.keptWaits()).toBe(false);
		}
	);

	it.each([
		['with a password, after a lost login', true, () => page.startSession('ben', 'x')],
		['with a card, after a lost login', true, () => page.startCardSession('ben')],
		['while the first one is still logged in', false, () => page.startSession('ben', 'x')]
	])('is erased when somebody else logs in %s', async (_, lost, login) => {
		if (lost) await lose();
		await login();
		expect(await opens()).toEqual(closed);
		expect(here()).toBe(false);
		expect(phone.of('api-cache').size).toBe(0);
	});

	it('is erased when the login is lost on a phone that several people use', async () => {
		localStorage.setItem('papadam:shared-phone', '1');
		await lose();
		expect(here()).toBe(false);
	});

	it('is erased at log out', async () => {
		await page.clearSession();
		expect(here()).toBe(false);
	});

	it('is erased when the phone cannot forget who was logged in', async () => {
		vi.spyOn(IDBObjectStore.prototype, 'delete').mockImplementation(() => {
			throw new Error('broken storage');
		});
		await lose();
		vi.restoreAllMocks();
		expect(here()).toBe(false);
	});

	it('stays locked when nothing says whose it is', async () => {
		phone.of(page.KEPT_CACHE).delete('/kept/owner');
		expect(await opens()).toEqual(closed);
	});
});
