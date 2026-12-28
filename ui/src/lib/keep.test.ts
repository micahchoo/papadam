import { beforeEach, describe, expect, it, vi } from 'vitest';

const api = vi.hoisted(() => {
	const answer = (url: string, data: unknown) => Promise.resolve({ data, config: { url } });
	return {
		answer,
		KEPT_CACHE: 'kept',
		groups: { get: vi.fn((id: number) => answer(`/group/${id}/`, { id })) },
		archive: { list: vi.fn(), get: vi.fn((u: string) => answer(`/archive/${u}/`, { uuid: u })) },
		annotations: {
			byMedia: vi.fn((u: string) =>
				answer(`/notes/${u}/`, [
					{ uuid: `note-${u}`, annotation_audio: `http://f/n-${u}`, annotation_video: null }
				])
			)
		},
		mediaRelation: { mediaRefs: vi.fn((u: string) => answer(`/refs/${u}/`, [])) }
	};
});
vi.mock('#lib/api.ts', () => api);

const store = new Map<string, Response>();
const cache = {
	match: (k: string) => Promise.resolve(store.get(k)?.clone()),
	put: (k: string, r: Response) => Promise.resolve(void store.set(k, r)),
	delete: (k: string) => Promise.resolve(store.delete(k))
};
vi.stubGlobal('caches', { open: () => Promise.resolve(cache), match: cache.match });
const download = vi.fn();
vi.stubGlobal('fetch', download);

import { keepCollection, keptCollection, removeKept } from './keep';

const recordings = (...uuids: string[]) =>
	api.archive.list.mockImplementation(() =>
		api.answer('/list/', {
			results: uuids.map((uuid) => ({ uuid, upload: `http://f/${uuid}`, orig_size: 1 })),
			next: null
		})
	);
const keep = (signal = new AbortController().signal) => keepCollection(7, signal, () => undefined);

beforeEach(() => {
	store.clear();
	download.mockReset().mockImplementation(() => Promise.resolve(new Response('sound')));
});

describe('keeping a collection', () => {
	it('gets the files once, also when it is brought up to date', async () => {
		recordings('a');
		await keep();
		recordings('a', 'b');
		await keep();
		const links = download.mock.calls.map(([link]) => link as string);
		expect(links.sort()).toEqual(['http://f/a', 'http://f/b', 'http://f/n-a', 'http://f/n-b']);
		expect((await keptCollection(7))?.complete).toBe(true);
	});

	it('after a break it knows what is here, and goes on', async () => {
		recordings('a', 'b');
		download.mockImplementation((link: string) =>
			link.endsWith('/b')
				? Promise.reject(new TypeError('no network'))
				: Promise.resolve(new Response('sound'))
		);
		await expect(keep()).rejects.toThrow();
		expect((await keptCollection(7))?.complete).toBe(false);
		download.mockClear().mockImplementation(() => Promise.resolve(new Response('sound')));
		expect((await keep()).complete).toBe(true);
		expect(download.mock.calls.map(([link]) => link as string)).not.toContain('http://f/a');
	});

	it('an expired link is an error and not a recording', async () => {
		recordings('a');
		download.mockImplementation(() => Promise.resolve(new Response('gone', { status: 404 })));
		await expect(keep()).rejects.toThrow();
		expect([...store.keys()].some((k) => k.includes('/file/'))).toBe(false);
	});

	it('what left the collection leaves the phone, and removing leaves nothing', async () => {
		recordings('a', 'b');
		await keep();
		recordings('b');
		await keep();
		expect([...store.keys()].filter((k) => /[/-]a(\/|$)/.test(k))).toEqual([]);
		await removeKept(7);
		expect(store.size).toBe(0);
	});
});
