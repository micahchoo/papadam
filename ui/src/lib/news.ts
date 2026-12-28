/** How many things wait for this person; the menu shows it on every page. */

import { writable } from 'svelte/store';
import { news as api } from '#lib/api.ts';

export const waiting = writable(0);

const PAUSE = 60_000;
let asked = -PAUSE;

/** Asks at most once a minute, because every opened page calls this */
export async function countNews(now = performance.now()): Promise<void> {
	if (now - asked < PAUSE) return;
	asked = now;
	try {
		const { data } = await api.get();
		waiting.set(
			data.new +
				data.take_back +
				data.asks +
				data.guests.length +
				data.changes +
				(data.disk_free === null ? 0 : 1)
		);
	} catch {
		// A number in the menu is not worth an error message
	}
}
