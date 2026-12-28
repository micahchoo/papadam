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
vi.mock('hls.js', () => ({ default: class {} }));

const store = new Map<string, Response>();
const cache = {
	match: (k: string) => Promise.resolve(store.get(k)?.clone()),
	put: (k: string, r: Response) => Promise.resolve(void store.set(k, r)),
	// By name, or by a request that keys() gave
	delete: (k: string | Request) => {
		const names = [...store.keys()].filter(
			(n) => n === k || (typeof k !== 'string' && new URL(n, location.href).href === k.url)
		);
		names.forEach((n) => store.delete(n));
		return Promise.resolve(names.length > 0);
	},
	add: async (k: string) => void store.set(k, await (download(k) as Promise<Response>)),
	keys: () => Promise.resolve([...store.keys()].map((k) => new Request(new URL(k, location.href))))
};
vi.stubGlobal('caches', {
	has: () => Promise.resolve(store.size > 0),
	open: () => Promise.resolve(cache),
	match: cache.match
});
const download = vi.fn();
vi.stubGlobal('fetch', download);

import { bringPlayer, dropOldPlayers } from './late-scripts';
import { keepCollection, keptCollection, keptFile, removeKept } from './keep';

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

describe('a spoken note that the server has converted', () => {
	const folder = (sign: string) => `http://f/api/v1/files/${sign}/annotate/audio/5`;
	const HLS = 'http://localhost/_app/immutable/chunks/player.old.js';
	const scripts = vi.spyOn(performance, 'getEntriesByType');
	let sound = 'one';
	let sign = 'signed-1';
	const link = () => `${folder(sign)}/${sound}_.m3u8`;
	const asked = () => download.mock.calls.map(([address]) => address as string);
	const pieces = () => ['0', '1'].map((n) => `${folder(sign)}/${sound}_${n}.ts`);

	beforeEach(() => {
		sound = 'one';
		sign = 'signed-1';
		recordings('a');
		scripts.mockReturnValue([{ name: HLS }, { name: HLS }] as PerformanceEntryList);
		api.annotations.byMedia.mockImplementation((u: string) =>
			api.answer(`/notes/${u}/`, [
				{ uuid: `note-${u}`, annotation_audio: link(), annotation_video: null }
			])
		);
		download.mockImplementation((address: string) =>
			Promise.resolve(
				new Response(
					address.endsWith('.m3u8')
						? `#EXTM3U\n#EXTINF:10,\n${sound}_0.ts\n#EXTINF:3,\n${sound}_1.ts\n#EXT-X-ENDLIST\n`
						: 'x'.repeat(1000)
				)
			)
		);
	});

	/** What a player does with the address: it reads the list, then asks for each piece */
	async function play(): Promise<number> {
		const address = await keptFile('note-a', link());
		if (!address) return 0;
		const list = await (await cache.match(address))?.text();
		let heard = 0;
		for (const piece of (list ?? '').split('\n').filter((l) => l && !l.startsWith('#'))) {
			const at = new URL(piece, new URL(address, location.href)).pathname;
			heard += (await (await cache.match(at))?.text())?.length ?? 0;
		}
		return heard;
	}

	it('is here with all its sound, and the size says so', async () => {
		const kept = await keep();
		expect(await play()).toBe(2000);
		const files = [...store].filter(([key]) => /\/file\/|_app/.test(key));
		const sizes = await Promise.all(files.map(async ([, r]) => (await r.clone().text()).length));
		expect(kept.bytes).toBe(sizes.reduce((sum, size) => sum + size));
	});

	it('is not sent again when only the signature of its link is new', async () => {
		const first = await keep();
		download.mockClear();
		sign = 'signed-2';
		expect((await keep()).bytes).toBe(first.bytes);
		expect(asked()).toEqual([]);
		expect(await play()).toBe(2000);
	});

	it('is replaced when its author speaks it again', async () => {
		await keep();
		sound = 'two';
		await keep();
		expect(await play()).toBe(2000);
		expect([...store.keys()].filter((k) => k.includes('/one_'))).toEqual([]);
	});

	it('takes the place of the list without sound that an older version kept', async () => {
		store.set('/kept/file/note-a', new Response('#EXTM3U'));
		store.set(
			'/kept/collection/7',
			new Response(JSON.stringify({ complete: true, entries: ['/kept/file/note-a'] }))
		);
		await keep();
		expect(store.has('/kept/file/note-a')).toBe(false);
		expect(await play()).toBe(2000);
	});

	it('does not count as kept when a piece is missing, and goes on from there', async () => {
		const works = download.getMockImplementation();
		download.mockImplementation((address: string) =>
			address === pieces()[1]
				? Promise.reject(new TypeError('no network'))
				: (works?.(address) as Promise<Response>)
		);
		await expect(keep()).rejects.toThrow();
		expect(await keptFile('note-a', link())).toBeNull();
		download.mockClear().mockImplementation(works ?? (() => undefined));
		await keep();
		expect(asked()).not.toContain(pieces()[0]);
		expect(await play()).toBe(2000);
	});

	it('brings the script that plays it, which stays while one collection needs it', async () => {
		await keep();
		await keepCollection(8, new AbortController().signal, () => undefined);
		await removeKept(7);
		expect(store.has(HLS)).toBe(true);
		await removeKept(8);
		expect(store.size).toBe(0);
	});

	describe('after a new version of papadam, with a player of another name', () => {
		const NEW = '/_app/immutable/chunks/player.new.js';

		it('has that player too, and the old one goes when nothing uses it', async () => {
			await keep();
			await bringPlayer('kept', NEW);
			expect([store.has(HLS), store.has(NEW)]).toEqual([true, true]);
			await dropOldPlayers('kept', NEW);
			expect([store.has(HLS), store.has(NEW)]).toEqual([false, true]);
		});

		it('keeps it while another collection has spoken notes', async () => {
			await keep();
			await keepCollection(8, new AbortController().signal, () => undefined);
			await bringPlayer('kept', NEW);
			await removeKept(8);
			expect(store.has(NEW)).toBe(true);
			await removeKept(7);
			expect(store.size).toBe(0);
		});

		it('fetches nothing when no kept note needs a player', async () => {
			await bringPlayer('kept', NEW);
			api.annotations.byMedia.mockImplementation((u: string) => api.answer(`/notes/${u}/`, []));
			await keep();
			download.mockClear();
			await bringPlayer('kept', NEW);
			expect(asked()).toEqual([]);
		});
	});
});
