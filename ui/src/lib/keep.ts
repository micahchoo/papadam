/**
 * Keeps a whole collection on this device: what the pages ask the server for,
 * and the files. Without a network the service worker answers from here.
 * Only the person who kept it can open it, and logging out erases it; see kept-lock.ts.
 */

import { resolve } from '$app/paths';
import axios from 'axios';
import type { AxiosResponse } from 'axios';
import { annotations, archive, groups, mediaRelation } from '#lib/api.ts';
import type { MediaStore } from '#lib/api.ts';
import { KEPT_CACHE, keptOfPerson, openKept, OWNERLESS_CACHE } from '#lib/kept-lock.ts';
import { hasStream, isPlayer } from '#lib/late-scripts.ts';

export interface Kept {
	at: string;
	bytes: number;
	/** False: it stopped halfway */
	complete: boolean;
	/** Every address that belongs to this collection */
	entries: string[];
}

/** The links to files change; the uuid of a recording or a note does not */
const fileKey = (uuid: string): string => `${resolve('')}kept/file/${uuid}`;

/** A converted note is a list of short pieces. Its name is new with each new sound. */
const isStream = (link: string): boolean => link.includes('.m3u8');

/** The service worker answers here. The list and its pieces are neighbours, as on the server. */
const streamKey = (uuid: string, link: string): string =>
	`${fileKey(uuid)}/${new URL(link, location.href).pathname.split('/').pop() ?? ''}`;

const LISTS = `${resolve('')}kept/collection/`;
const listKey = (groupId: number): string => `${LISTS}${groupId}`;

// savePlayer looks for a script among all that the page has loaded. The browser
// remembers 250 files, and a long visit loads more.
if (typeof performance !== 'undefined') performance.setResourceTimingBufferSize?.(5000);

/** What the collection page asks for. It must be the same address there and here. */
export const recordingsPage = (groupId: number, page = 1) =>
	archive.list({
		searchFrom: 'selected_collections',
		searchCollections: String(groupId),
		...(page > 1 ? { page } : {})
	});

export async function keptCollection(groupId: number): Promise<Kept | null> {
	const found = await openKept(listKey(groupId));
	return found ? ((await found.json()) as Kept) : null;
}

/**
 * An address for a player, or null. The caller releases it with URL.revokeObjectURL.
 * link is what the server gives for a note: it tells if this is a stream, and which.
 */
export async function keptFile(uuid: string, link = ''): Promise<string | null> {
	if (!uuid) return null;
	if (isStream(link)) {
		const list = streamKey(uuid, link);
		if (await openKept(list)) return list;
	}
	const found = await openKept(fileKey(uuid));
	return found ? URL.createObjectURL(await found.blob()) : null;
}

export async function allRecordings(
	groupId: number,
	save: (r: AxiosResponse) => Promise<void> = () => Promise.resolve()
): Promise<MediaStore[]> {
	const found: MediaStore[] = [];
	for (let page = 1; ; page++) {
		const response = await recordingsPage(groupId, page);
		await save(response);
		found.push(...response.data.results);
		if (response.data.next === null) return found;
	}
}

/** About how much it needs. Notes with sound come on top. */
export async function sizeOf(groupId: number): Promise<number> {
	return (await allRecordings(groupId)).reduce((sum, r) => sum + r.orig_size, 0);
}

/**
 * Take these away, but not what another kept collection needs too. The script that
 * plays goes with the last stream: a new version brings its own, which is in no list.
 */
async function forget(cache: Cache, groupId: number, keys: Iterable<string>): Promise<void> {
	const needed = new Set<string>();
	for (const { url } of await cache.keys()) {
		const id = Number(new URL(url).pathname.split(LISTS)[1]);
		if (!id || id === groupId) continue;
		for (const entry of (await keptCollection(id))?.entries ?? []) needed.add(entry);
	}
	for (const key of keys) if (!needed.has(key) && !isPlayer(key)) await cache.delete(key);
	const left = await cache.keys();
	if (hasStream(left)) return;
	for (const request of left) if (isPlayer(request.url)) await cache.delete(request);
}

/**
 * Keep it, or bring it up to date: files that are here already are not sent again.
 * When it stops halfway, the next time goes on from there.
 */
export async function keepCollection(
	groupId: number,
	signal: AbortSignal,
	onprogress: (done: number, of: number) => void
): Promise<Kept> {
	const cache = await keptOfPerson();
	const ownerless = await caches.open(OWNERLESS_CACHE);
	const before = (await keptCollection(groupId))?.entries ?? [];
	const now = new Set<string>();
	let bytes = 0;

	const put = async (key: string, response: Response): Promise<void> => {
		signal.throwIfAborted();
		await cache.put(key, response);
		now.add(key);
	};
	const save = (response: AxiosResponse): Promise<void> =>
		put(
			axios.getUri(response.config),
			new Response(JSON.stringify(response.data), {
				headers: { 'Content-Type': 'application/json' }
			})
		);
	const get = async (link: string): Promise<Response> => {
		const response = await fetch(link, { signal });
		if (!response.ok) throw new Error(`[dev] ${response.status} for a file`);
		return response;
	};
	const saveFile = async (key: string, link: string): Promise<void> => {
		let file = await cache.match(key);
		if (!file) {
			// The server has just given us its link, so this person may have it
			const older = await ownerless.match(key);
			await put(key, older ?? (await get(link)));
			await ownerless.delete(key);
			file = await cache.match(key);
		}
		now.add(key);
		bytes += (await file?.blob())?.size ?? 0;
	};
	/** hls.js. Only the build knows its address, which is new when hls.js is new. */
	const savePlayer = async (): Promise<void> => {
		await import('hls.js');
		// A script that was asked for twice is there twice
		const loaded = new Set(performance.getEntriesByType('resource').map((r) => r.name));
		for (const name of loaded) if (isPlayer(name)) await saveFile(name, name);
	};
	let player: Promise<void> | undefined;
	/** The server makes one quality of a note, small enough for a phone, so all of it is kept */
	const saveStream = async (uuid: string, link: string): Promise<void> => {
		player ??= savePlayer();
		await player;
		const key = streamKey(uuid, link);
		const list = await ((await cache.match(key)) ?? (await get(link))).text();
		for (const piece of list.split(/\r?\n/).filter((line) => line && !line.startsWith('#'))) {
			const from = new URL(piece, new URL(link, location.href));
			await saveFile(new URL(piece, new URL(key, location.href)).pathname, from.href);
		}
		// Last: a list that is here has all its pieces
		const type = { 'Content-Type': 'application/vnd.apple.mpegurl' };
		await put(key, new Response(list, { headers: type }));
		bytes += list.length;
	};
	/** After each recording: a page can close at any moment, and nothing may get lost */
	const note = async (complete: boolean): Promise<Kept> => {
		const kept = {
			at: new Date().toISOString(),
			bytes,
			complete,
			entries: [...(complete ? now : new Set([...before, ...now]))]
		};
		await cache.put(listKey(groupId), new Response(JSON.stringify(kept)));
		return kept;
	};

	// Else the browser may erase it when the phone is full
	void navigator.storage?.persist?.();
	try {
		await save(await groups.get(groupId));
		const recordings = await allRecordings(groupId, save);
		for (const [done, recording] of recordings.entries()) {
			onprogress(done, recordings.length);
			const notes = await annotations.byMedia(recording.uuid);
			await save(notes);
			await save(await mediaRelation.mediaRefs(recording.uuid));
			await save(await archive.get(recording.uuid));
			if (recording.upload) await saveFile(fileKey(recording.uuid), recording.upload);
			for (const n of notes.data) {
				const link = n.annotation_audio ?? n.annotation_video;
				if (!link) continue;
				await (isStream(link) ? saveStream(n.uuid, link) : saveFile(fileKey(n.uuid), link));
			}
			await note(false);
		}
	} catch (err) {
		await note(false);
		throw err;
	}
	await forget(
		cache,
		groupId,
		before.filter((key) => !now.has(key))
	);
	return note(true);
}

export async function removeKept(groupId: number): Promise<void> {
	const cache = await caches.open(KEPT_CACHE);
	await forget(cache, groupId, (await keptCollection(groupId))?.entries ?? []);
	await cache.delete(listKey(groupId));
	const more = (await cache.keys()).some(({ url }) => new URL(url).pathname.startsWith(LISTS));
	// Else the login page would speak of things that are not here
	if (!more) await caches.delete(KEPT_CACHE);
}
