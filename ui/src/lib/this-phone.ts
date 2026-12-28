/** What a person chose for this phone, whoever uses it. */

import { derived, readable, writable } from 'svelte/store';
import type { Readable } from 'svelte/store';
import { connection } from '#lib/outbox.ts';

const LARGE = 'papadam:large';
const LOW_DATA = 'papadam:low-data';
export const PHONE_CHOICES = [LARGE, LOW_DATA];

/** Several people use this phone; see shared-phone.ts */
export const SHARED = 'papadam:shared-phone';
export function isShared(): boolean {
	try {
		return localStorage.getItem(SHARED) === '1';
	} catch {
		return false;
	}
}

interface Choice extends Readable<boolean> {
	set: (on: boolean) => void;
	/** On, and not because a person chose it */
	byPhone: Readable<boolean>;
}

/**
 * Until a person chooses, it is what the phone says. That is never stored: it
 * changes with the network.
 */
function choice(key: string, phone: Readable<boolean> = readable(false)): Choice {
	let stored: string | null = null;
	try {
		stored = localStorage.getItem(key);
	} catch {
		// Then it is for this visit only
	}
	const chosen = writable(stored === null ? null : stored === '1');
	const set = (next: boolean): void => {
		try {
			localStorage.setItem(key, next ? '1' : '0');
		} catch {
			// As above
		}
		chosen.set(next);
	};
	return {
		subscribe: derived([chosen, phone], ([$chosen, $phone]) => $chosen ?? $phone).subscribe,
		set,
		byPhone: derived([chosen, phone], ([$chosen, $phone]) => $chosen === null && $phone)
	};
}

/** The Data Saver of Android. The browser reports it only where data costs money. */
const savesData = readable(false, (set) => {
	const network = connection();
	const read = (): void => set(network?.saveData === true);
	read();
	// Old browsers have the first without the second
	network?.addEventListener?.('change', read);
	return () => network?.removeEventListener?.('change', read);
});

/** Large buttons and letters, and fewer things on a page; app.css does the work */
export const large = choice(LARGE);
/** The smallest sound and video, and no picture that nobody asked for */
export const lowData = choice(LOW_DATA, savesData);
