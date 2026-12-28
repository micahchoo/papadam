/** What a person chose for this phone, whoever uses it. */

import { writable } from 'svelte/store';
import type { Readable } from 'svelte/store';

const LARGE = 'papadam:large';
const LOW_DATA = 'papadam:low-data';
export const PHONE_CHOICES = [LARGE, LOW_DATA];

interface Choice extends Readable<boolean> {
	set: (on: boolean) => void;
}

function choice(key: string): Choice {
	let on = false;
	try {
		on = localStorage.getItem(key) === '1';
	} catch {
		// Then it is for this visit only
	}
	const store = writable(on);
	const set = (next: boolean): void => {
		try {
			if (next) localStorage.setItem(key, '1');
			else localStorage.removeItem(key);
		} catch {
			// As above
		}
		store.set(next);
	};
	return { subscribe: store.subscribe, set };
}

/** Large buttons and letters, and fewer things on a page; app.css does the work */
export const large = choice(LARGE);
/** The smallest sound and video, and no picture that nobody asked for */
export const lowData = choice(LOW_DATA);
