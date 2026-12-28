/** What the small player at the bottom plays, on every page. */

import { writable } from 'svelte/store';
import type { MediaStore } from '#lib/api.ts';

export interface Track {
	uuid: string;
	name: string;
	group: number;
	/** What the page before had already, so that the sound goes on at once. Its links can be old. */
	file?: Pick<MediaStore, 'upload' | 'stream_url'>;
}

export interface Queue {
	tracks: Track[];
	at: number;
	/** Where the first one starts: a person can leave its page in the middle */
	from: number;
}

export const queue = writable<Queue | null>(null);

export function playInRow(tracks: Track[], from = 0): void {
	queue.set(tracks.length ? { tracks, at: 0, from } : null);
}

/** After the last one the player goes away */
export function step(by: 1 | -1): void {
	queue.update((q) => {
		if (!q) return q;
		const at = Math.max(0, q.at + by);
		return at < q.tracks.length ? { ...q, at, from: 0 } : null;
	});
}

export const closeQueue = (): void => queue.set(null);
