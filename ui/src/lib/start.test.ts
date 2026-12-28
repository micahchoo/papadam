import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { get } from 'svelte/store';
import type * as Axios from 'axios';

const SITE = 'http://api.test';
const NEW_SITE = 'http://new.test';
const ME = '/auth/users/me/';
const LOOK = '/api/v1/uiconfig/';

const tokenOf = (id: number) => `x.${btoa(JSON.stringify({ user_id: String(id) }))}.x`;
const person = (id: number, role = 'keeper') => ({
	id,
	username: `person ${id}`,
	groups: [{ id: 1, name: 'Voices', is_public: true, role }]
});
const look = (color_scheme = 'default') => ({
	brand_name: 'Archive',
	primary_color: '#111111',
	accent_color: '#222222',
	font_scale: 1,
	profile: 'standard',
	color_scheme,
	voice_enabled: false,
	language: 'en',
	exhibit_config: { enabled: true }
});

/** What the service worker saved at the last visit, and what the server says now */
let saved: Record<string, unknown>;
let server: Record<string, unknown>;
/** The server answers when this is over; until then it is slow */
let answers: () => void;
let asked: string[];
const reload = vi.fn();
let opened: string;

beforeEach(() => {
	vi.resetModules();
	vi.stubEnv('VITE_API_URL', '');
	localStorage.clear();
	reload.mockClear();
	asked = [];
	opened = 'navigate';
	document.documentElement.removeAttribute('data-color-scheme');
	saved = { '/config.json': { API_URL: SITE }, [SITE + LOOK]: look(), [SITE + ME]: person(1) };
	server = {
		'/config.json': { API_URL: SITE },
		[SITE + LOOK]: look(),
		[SITE + ME]: person(1),
		[NEW_SITE + LOOK]: look(),
		[NEW_SITE + ME]: person(1)
	};
	const slow = new Promise<void>((done) => (answers = done));
	const ask = async (url: string): Promise<unknown> => {
		asked.push(url);
		await slow;
		if (server[url] === undefined) throw new TypeError('Failed to fetch');
		return server[url];
	};
	vi.stubGlobal('fetch', async (url: string) => {
		const answer = await ask(url);
		return new Response(typeof answer === 'string' ? answer : JSON.stringify(answer));
	});
	vi.stubGlobal('caches', {
		match: (url: string) =>
			Promise.resolve(url in saved ? new Response(JSON.stringify(saved[url])) : undefined),
		open: () =>
			Promise.resolve({
				put: async (url: string, answer: Response) => {
					saved[url] = await answer.json();
				}
			})
	});
	vi.stubGlobal('location', { origin: 'http://site.test', reload });
	vi.spyOn(performance, 'getEntriesByType').mockImplementation(
		() => [{ type: opened }] as unknown as PerformanceEntryList
	);
	vi.doMock('axios', async (original) => {
		const { default: axios, ...rest } = await original<typeof Axios>();
		axios.defaults.adapter = async (config) => ({
			data: await ask(axios.getUri(config)),
			status: 200,
			statusText: '',
			headers: {},
			config
		});
		return { default: axios, ...rest };
	});
});
afterEach(() => {
	vi.doUnmock('axios');
	vi.unstubAllGlobals();
	vi.unstubAllEnvs();
	vi.restoreAllMocks();
});

const login = (id: number) => localStorage.setItem('access_token', tokenOf(id));
const settled = () => new Promise((done) => setTimeout(done, 20));

/** Opens the app. "drawn": a page may show; "changes": how often each store told its pages */
async function open() {
	const { start } = await import('#lib/start.ts');
	const stores = await import('#lib/stores.ts');
	const api = await import('#lib/api.ts');
	const page = { drawn: false, people: [] as (string | null)[], ...stores, api };
	stores.currentUser.subscribe((me) => page.people.push(me?.username ?? null));
	void start().then(() => (page.drawn = true));
	await settled();
	return page;
}
const scheme = () => document.documentElement.dataset['colorScheme'];

describe('a phone that was here before', () => {
	it('draws before the server answers, for the person and in the colours of the last visit', async () => {
		login(1);
		saved[SITE + LOOK] = look('high-contrast');
		const page = await open();
		expect(page.drawn).toBe(true);
		expect(get(page.currentUser)?.username).toBe('person 1');
		expect(scheme()).toBe('high-contrast');
	});

	it('draws at once for a visitor without a login, and names nobody', async () => {
		const page = await open();
		expect(page.drawn).toBe(true);
		expect(get(page.currentUser)).toBeNull();
	});

	it('tells the pages nothing when the answers of the server are the same', async () => {
		login(1);
		const page = await open();
		const before = [...page.people];
		answers();
		await settled();
		expect(asked).toEqual(expect.arrayContaining(['/config.json', SITE + ME, SITE + LOOK]));
		expect(page.people).toEqual(before);
	});

	it('takes a new role and a new look when the server answers', async () => {
		login(1);
		server[SITE + ME] = person(1, 'listener');
		server[SITE + LOOK] = look('warm');
		const page = await open();
		expect(get(page.canAdd)(1)).toBe(true);
		answers();
		await settled();
		expect(get(page.canAdd)(1)).toBe(false);
		expect(scheme()).toBe('warm');
	});

	it('keeps what a page learned about the person meanwhile', async () => {
		login(1);
		const page = await open();
		page.currentUser.set(person(2) as never);
		server[SITE + ME] = person(1, 'listener');
		answers();
		await settled();
		expect(get(page.currentUser)?.username).toBe('person 2');
	});

	it('stays as it is without a network', async () => {
		login(1);
		server = {};
		const page = await open();
		answers();
		await settled();
		expect(page.drawn).toBe(true);
		expect(get(page.currentUser)?.username).toBe('person 1');
		expect(reload).not.toHaveBeenCalled();
	});
});

describe('it waits for the server', () => {
	const waits = async () => {
		const page = await open();
		expect(page.drawn).toBe(false);
		expect(page.people).toEqual([null]);
		answers();
		await settled();
		expect(page.drawn).toBe(true);
		return page;
	};

	it('when the saved person is not the one who is logged in', async () => {
		login(2);
		server[SITE + ME] = person(2);
		const page = await waits();
		expect(page.people).not.toContain('person 1');
		expect(get(page.currentUser)?.username).toBe('person 2');
	});

	it.each([
		['the person', SITE + ME],
		['the look', SITE + LOOK],
		['the address of the server', '/config.json']
	])('when %s was not saved', async (_what, url) => {
		login(1);
		saved = Object.fromEntries(Object.entries(saved).filter(([key]) => key !== url));
		const page = await waits();
		expect(get(page.currentUser)?.username).toBe('person 1');
	});

	it('in a browser that saves nothing', async () => {
		login(1);
		vi.stubGlobal('caches', undefined);
		await waits();
	});
});

describe('a server that moved', () => {
	beforeEach(() => {
		login(1);
		server['/config.json'] = { API_URL: NEW_SITE };
	});

	it('opens the page again, once, and then asks only the new address', async () => {
		await open();
		answers();
		await settled();
		expect(reload).toHaveBeenCalledTimes(1);

		vi.resetModules();
		opened = 'reload';
		saved[NEW_SITE + LOOK] = look();
		saved[NEW_SITE + ME] = person(1);
		asked = [];
		const page = await open();
		await settled();
		expect(page.drawn).toBe(true);
		expect(asked.filter((url) => url.startsWith(SITE))).toEqual([]);
		expect(reload).toHaveBeenCalledTimes(1);
	});

	it.each([
		['the page was already opened again', () => (opened = 'reload')],
		[
			'the person already does something',
			() => vi.stubGlobal('navigator', { userActivation: { hasBeenActive: true } })
		]
	])('leaves the page when %s, but asks the new address', async (_when, given) => {
		given();
		const page = await open();
		answers();
		await settled();
		expect(reload).not.toHaveBeenCalled();
		await page.api.auth.me();
		expect(asked.at(-1)).toBe(NEW_SITE + ME);
	});

	it('does not take the login page of a Wi-Fi for a new address', async () => {
		server['/config.json'] = '<html>Welcome</html>';
		await open();
		answers();
		await settled();
		expect(reload).not.toHaveBeenCalled();
	});
});
