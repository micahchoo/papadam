/** How many things wait for this person; the menu shows it on every page. */

import { readonly, writable } from 'svelte/store';
import { news as api } from '#lib/api.ts';

const number = writable(0);
export const waiting = readonly(number);

const PAUSE = 60_000;
let asked = -PAUSE;
let latest = 0;
let listed = 0;

/** The news page read the whole list: its number is newer than an answer on its way */
export function counted(count: number, now = performance.now()): void {
	latest++;
	asked = now;
	number.set(count);
}

/** Asks at most once a minute, because every opened page calls this */
export async function countNews(now = performance.now()): Promise<void> {
	if (now - asked < PAUSE) return;
	asked = now;
	const mine = ++latest;
	try {
		const { data } = await api.count();
		if (mine !== latest) return;
		number.set(
			data.new +
				data.take_back +
				data.asks +
				data.guests.length +
				data.changes +
				(data.disk_free === null ? 0 : 1)
		);
		// The service worker saves the list: the new notes then open without a network
		if (data.new && data.new !== listed) void api.get().catch(() => undefined);
		listed = data.new;
	} catch {
		// A number in the menu is not worth an error message
	}
}
