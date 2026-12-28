/**
 * Unit tests for $lib/config
 *
 * config.ts and api.ts hold module-level state. Each test resets the modules
 * via vi.resetModules() + dynamic import to get a clean slate.
 */

import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';

beforeEach(() => {
	vi.resetModules();
	// Clear VITE_API_URL/VITE_CRDT_URL so .env.local values don't short-circuit config.ts.
	// Tests that need a specific value stub it explicitly; afterEach calls vi.unstubAllEnvs().
	vi.stubEnv('VITE_API_URL', '');
	vi.stubEnv('VITE_CRDT_URL', '');
});

afterEach(() => {
	vi.unstubAllGlobals();
	vi.unstubAllEnvs();
});

describe('getUIConfig', () => {
	it('returns null before loadUIConfig is called', async () => {
		const { getUIConfig } = await import('#lib/config.ts');
		expect(getUIConfig()).toBeNull();
	});
});

describe('loadConfig', () => {
	it('fetches /config.json and populates apiUrl + crdtUrl', async () => {
		vi.stubGlobal(
			'fetch',
			vi.fn().mockResolvedValue({
				json: () => Promise.resolve({ API_URL: 'http://api.test', CRDT_URL: 'ws://crdt.test' })
			})
		);
		const { loadConfig, getConfig } = await import('#lib/config.ts');
		const cfg = await loadConfig();
		expect(cfg.apiUrl).toBe('http://api.test');
		expect(cfg.crdtUrl).toBe('ws://crdt.test');
		// Absolute, so it also resolves from a deep page such as /groups/1/media/2.
		expect(fetch).toHaveBeenCalledWith('/config.json');
		// getConfig() should reflect the loaded values
		expect(getConfig().apiUrl).toBe('http://api.test');
	});

	it('fetches config.json from inside the folder the site is served from', async () => {
		vi.doMock('$app/paths', () => ({ resolve: (path: string) => `/papadam/${path}` }));
		vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ json: () => Promise.resolve({}) }));
		const { loadConfig } = await import('#lib/config.ts');
		await loadConfig();
		expect(fetch).toHaveBeenCalledWith('/papadam/config.json');
		vi.doUnmock('$app/paths');
	});

	it('falls back to empty strings when /config.json fetch throws', async () => {
		vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new Error('ECONNREFUSED')));
		const { loadConfig } = await import('#lib/config.ts');
		const cfg = await loadConfig();
		expect(cfg.apiUrl).toBe('');
		expect(cfg.crdtUrl).toBe('');
	});

	it('is cached — fetch called only once on repeated calls', async () => {
		const mockFetch = vi.fn().mockResolvedValue({
			json: () => Promise.resolve({ API_URL: 'http://once.test', CRDT_URL: '' })
		});
		vi.stubGlobal('fetch', mockFetch);
		const { loadConfig } = await import('#lib/config.ts');
		await loadConfig();
		await loadConfig();
		expect(mockFetch).toHaveBeenCalledTimes(1);
	});

	it('skips fetch when VITE_API_URL env var is set', async () => {
		vi.stubEnv('VITE_API_URL', 'http://env.test');
		const mockFetch = vi.fn();
		vi.stubGlobal('fetch', mockFetch);
		const { loadConfig } = await import('#lib/config.ts');
		const cfg = await loadConfig();
		expect(mockFetch).not.toHaveBeenCalled();
		expect(cfg.apiUrl).toBe('http://env.test');
	});
});

describe('loadConfig — adversarial', () => {
	it('handles malformed JSON gracefully (falls back to defaults)', async () => {
		vi.stubGlobal(
			'fetch',
			vi.fn().mockResolvedValue({
				json: () => Promise.reject(new SyntaxError('Unexpected token'))
			})
		);
		const { loadConfig } = await import('#lib/config.ts');
		const cfg = await loadConfig();
		expect(cfg.apiUrl).toBe('');
		expect(cfg.crdtUrl).toBe('');
	});

	it('handles partial config (API_URL only, no CRDT_URL)', async () => {
		vi.stubGlobal(
			'fetch',
			vi.fn().mockResolvedValue({
				json: () => Promise.resolve({ API_URL: 'http://partial.test' })
			})
		);
		const { loadConfig } = await import('#lib/config.ts');
		const cfg = await loadConfig();
		expect(cfg.apiUrl).toBe('http://partial.test');
		expect(cfg.crdtUrl).toBe('');
	});

	it('handles empty object {} — both fields fall back to empty string', async () => {
		vi.stubGlobal(
			'fetch',
			vi.fn().mockResolvedValue({
				json: () => Promise.resolve({})
			})
		);
		const { loadConfig } = await import('#lib/config.ts');
		const cfg = await loadConfig();
		expect(cfg.apiUrl).toBe('');
		expect(cfg.crdtUrl).toBe('');
	});

	it('takes an answer that is not an object as an empty one', async () => {
		vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response('null')));
		const { loadConfig } = await import('#lib/config.ts');
		expect((await loadConfig()).apiUrl).toBe('');
	});
});

describe('one config.json for the whole page', () => {
	const API = 'http://api.test';
	let sentTo: string[];

	/** The site opens: its settings, and the first thing it asks of the API */
	async function open() {
		const { default: axios } = await import('axios');
		axios.defaults.adapter = (config) => {
			sentTo.push(axios.getUri(config));
			return Promise.resolve({ data: {}, status: 200, statusText: '', headers: {}, config });
		};
		const { loadConfig, getConfig } = await import('#lib/config.ts');
		const { uiconfig } = await import('#lib/api.ts');
		return { loadConfig, getConfig, ask: () => uiconfig.get() };
	}
	const good = () => new Response(JSON.stringify({ API_URL: API }));

	beforeEach(() => {
		sentTo = [];
	});

	it('asks once for the settings and all requests, also when they come together', async () => {
		const mockFetch = vi.fn(() => Promise.resolve(good()));
		vi.stubGlobal('fetch', mockFetch);
		const { loadConfig, ask } = await open();
		await Promise.all([loadConfig(), loadConfig(), ask(), ask()]);
		await ask();
		expect(mockFetch).toHaveBeenCalledTimes(1);
		expect(sentTo.every((url) => url.startsWith(API))).toBe(true);
	});

	it.each([
		['there was no network', () => Promise.reject(new TypeError('Failed to fetch'))],
		['the server was starting', () => Promise.resolve(new Response('busy', { status: 502 }))]
	])('asks again after %s, and then uses the answer', async (_when, bad) => {
		vi.stubGlobal('fetch', vi.fn(good).mockImplementationOnce(bad as never));
		const { loadConfig, ask } = await open();
		expect((await loadConfig()).apiUrl).toBe('');
		await ask();
		expect(sentTo).toHaveLength(1);
		expect(sentTo[0]).toContain(API);
		expect((await loadConfig()).apiUrl).toBe(API);
	});

	it('does not ask again at a site without the file', async () => {
		const mockFetch = vi.fn(() => Promise.resolve(new Response('<html>', { status: 404 })));
		vi.stubGlobal('fetch', mockFetch);
		const { loadConfig, ask } = await open();
		await loadConfig();
		await ask();
		expect(mockFetch).toHaveBeenCalledTimes(1);
	});

	it('still sends the request when there are no settings', async () => {
		vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('Failed to fetch')));
		const { ask } = await open();
		await ask();
		expect(sentTo).toHaveLength(1);
	});
});

describe('getConfig', () => {
	it('returns current runtime config after loadConfig resolves', async () => {
		vi.stubGlobal(
			'fetch',
			vi.fn().mockResolvedValue({
				json: () => Promise.resolve({ API_URL: 'http://getconfig.test', CRDT_URL: 'ws://gc.test' })
			})
		);
		const { loadConfig, getConfig } = await import('#lib/config.ts');
		await loadConfig();
		const cfg = getConfig();
		expect(cfg.apiUrl).toBe('http://getconfig.test');
		expect(cfg.crdtUrl).toBe('ws://gc.test');
	});
});
