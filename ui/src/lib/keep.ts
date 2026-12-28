/**
 * Keeps a whole collection on this device: what the pages ask the server for,
 * and the files. Without a network the service worker answers from here.
 * clearSession in api.ts erases it, because phones are shared.
 */

import { resolve } from '$app/paths';
import axios from 'axios';
import type { AxiosResponse } from 'axios';
import { annotations, archive, groups, KEPT_CACHE, mediaRelation } from '#lib/api.ts';
import type { MediaStore } from '#lib/api.ts';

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

const listKey = (groupId: number): string => `${resolve('')}kept/collection/${groupId}`;

export const canKeep = (): boolean => typeof caches !== 'undefined';

/** What the collection page asks for. It must be the same address there and here. */
export const recordingsPage = (groupId: number, page = 1) =>
	archive.list({
		searchFrom: 'selected_collections',
		searchCollections: String(groupId),
		...(page > 1 ? { page } : {})
	});

export async function keptCollection(groupId: number): Promise<Kept | null> {
	if (!canKeep()) return null;
	const found = await caches.match(listKey(groupId), { cacheName: KEPT_CACHE });
	return found ? ((await found.json()) as Kept) : null;
}

/** An address for a player, or null. The caller releases it with URL.revokeObjectURL. */
export async function keptFile(uuid: string): Promise<string | null> {
	if (!uuid || !canKeep()) return null;
	const found = await caches.match(fileKey(uuid), { cacheName: KEPT_CACHE });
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
 * Keep it, or bring it up to date: files that are here already are not sent again.
 * When it stops halfway, the next time goes on from there.
 */
export async function keepCollection(
	groupId: number,
	signal: AbortSignal,
	onprogress: (done: number, of: number) => void
): Promise<Kept> {
	const cache = await caches.open(KEPT_CACHE);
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
	const saveFile = async (uuid: string, link: string | null): Promise<void> => {
		if (!link) return;
		const key = fileKey(uuid);
		let file = await cache.match(key);
		if (!file) {
			const response = await fetch(link, { signal });
			if (!response.ok) throw new Error(`[dev] ${response.status} for a file`);
			await put(key, response);
			file = await cache.match(key);
		}
		now.add(key);
		bytes += (await file?.blob())?.size ?? 0;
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
			await saveFile(recording.uuid, recording.upload);
			for (const n of notes.data) await saveFile(n.uuid, n.annotation_audio ?? n.annotation_video);
			await note(false);
		}
	} catch (err) {
		await note(false);
		throw err;
	}
	for (const key of before) if (!now.has(key)) await cache.delete(key);
	return note(true);
}

export async function removeKept(groupId: number): Promise<void> {
	const cache = await caches.open(KEPT_CACHE);
	for (const entry of (await keptCollection(groupId))?.entries ?? []) await cache.delete(entry);
	await cache.delete(listKey(groupId));
}
