/** A login that lasts longer than one access token, against a server that takes each refresh token once. */
import 'fake-indexeddb/auto';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { AxiosResponse, InternalAxiosRequestConfig } from 'axios';

const goneTo = vi.fn();
vi.stubGlobal('location', {
	set href(to: string) {
		goneTo(to);
	},
	get href() {
		return 'http://test/';
	},
	origin: 'http://test'
});
const erased = vi.fn(() => Promise.resolve(true));
vi.stubGlobal('caches', { delete: erased });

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
	if (path === '/auth/jwt/create/') return [200, pair()];
	if (path === '/auth/jwt/refresh/') {
		const { refresh } = JSON.parse(String(sent)) as { refresh: string };
		const taken = unused.delete(refresh);
		const answer = taken ? pair() : { detail: 'Token is blacklisted' };
		await meanwhile?.();
		return [taken ? 200 : 401, answer];
	}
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
	return { ...(await import('#lib/api.ts')), ...(await import('#lib/outbox.ts')) };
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
	asked = [];
	localStorage.clear();
	page = await openPage();
	await page.clearSession();
	await page.startSession('ann', 'secret');
	asked = [];
	erased.mockClear();
	goneTo.mockClear();
});

const stillLoggedIn = (): void => {
	expect(goneTo).not.toHaveBeenCalled();
	expect(erased).not.toHaveBeenCalled();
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
	it('comes when the server refuses, and then nothing stays', async () => {
		anHourLater();
		unused.clear();
		await expect(page.auth.me()).rejects.toThrow();
		expect(goneTo).toHaveBeenCalled();
		expect(erased).toHaveBeenCalledWith(page.KEPT_CACHE);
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
