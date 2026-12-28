import { expect, it, vi } from 'vitest';

/** Install the worker, as a browser does. Gives each file it asks for, and how. */
async function install(): Promise<Map<string, RequestCache>> {
	const asked = new Map<string, RequestCache>();
	const saved = new Map<string, Response>();
	const handlers = new Map<string, (event: unknown) => void>();
	const cache = {
		match: (request: Request) => Promise.resolve(saved.get(request.url)),
		put: (request: Request, answer: Response) => Promise.resolve(saved.set(request.url, answer))
	};
	let done: Promise<unknown> | undefined;
	class ExtendableEvent {
		waitUntil(work: Promise<unknown>) {
			done = work;
		}
	}

	vi.stubGlobal('__WB_DISABLE_DEV_LOGS', true);
	vi.stubGlobal('ExtendableEvent', ExtendableEvent);
	vi.stubGlobal('FetchEvent', class {});
	vi.stubGlobal('registration', { scope: location.href });
	vi.stubGlobal('caches', { open: () => Promise.resolve(cache), match: cache.match });
	vi.stubGlobal('fetch', (request: Request) => {
		asked.set(new URL(request.url).pathname, request.cache);
		return Promise.resolve(new Response('file'));
	});
	vi.stubGlobal('addEventListener', (name: string, handler: (event: unknown) => void) =>
		handlers.set(name, handler)
	);

	await import('./index.ts');
	handlers.get('install')?.(new ExtendableEvent());
	await done;
	return asked;
}

// The files are those in tests/mocks/app/manifest.ts
const asked = await install();

it('takes a script that the browser already has from the browser', () => {
	expect(asked.get('/_app/immutable/chunks/abc123.js')).toBe('default');
});

it('asks the server again for files that keep their name in a new version', () => {
	expect(asked.get('/')).toBe('reload');
	expect(asked.get('/icon-192.png')).toBe('reload');
});

it('saves a new picture, but not one that no page shows', () => {
	expect(asked.has('/img/new.png')).toBe(true);
	expect(asked.has('/img/cover.jpg')).toBe(false);
});
