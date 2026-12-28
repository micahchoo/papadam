/** One phone for several people: end a turn with one touch, or when nobody touches it. */

import { get, writable } from 'svelte/store';
import { clearSession } from '#lib/api.ts';
import { DEVICE_LANGUAGE } from '#lib/language.ts';
import { INSTALL_REFUSED } from '#lib/install.ts';
import { eraseKept } from '#lib/kept-lock.ts';
import { isShared, PHONE_CHOICES, SHARED } from '#lib/this-phone.ts';

/** What belongs to the phone. All the rest belongs to the person, and goes with them. */
const OF_THE_PHONE = new Set([SHARED, DEVICE_LANGUAGE, INSTALL_REFUSED, ...PHONE_CHOICES]);
export const QUIET_MS = 10 * 60_000;

export const sharedPhone = writable(isShared());

export function setShared(on: boolean): void {
	if (on) localStorage.setItem(SHARED, '1');
	else localStorage.removeItem(SHARED);
	sharedPhone.set(on);
	// What waits for a lost login must not wait among several people
	if (on && !localStorage.getItem('access_token')) void eraseKept();
}

/**
 * Take away everything of this person: the login, the kept files, where they
 * stopped listening. What waits in the outbox stays, under their name, and goes
 * out when they come back. With loseSession the kept files wait too.
 */
export async function forgetPerson(end = clearSession): Promise<void> {
	await end();
	for (const key of Object.keys(localStorage))
		if (!OF_THE_PHONE.has(key)) localStorage.removeItem(key);
}

// ── A turn that nobody ends ───────────────────────────────────────────────────

let working = 0;
/** A recording or an upload runs: the person may just look at it */
export async function whileWorking<T>(work: Promise<T>): Promise<T> {
	working++;
	try {
		return await work;
	} finally {
		working--;
		touched = Date.now();
	}
}

let touched = Date.now();
const LIFE = ['pointerdown', 'keydown', 'touchstart', 'scroll', 'timeupdate'] as const;

/** Calls back once when somebody is logged in and nobody touched the phone, and nothing played, for a while */
export function watchQuiet(somebody: () => boolean, end: () => void, quiet = QUIET_MS): () => void {
	const alive = (): void => {
		touched = Date.now();
	};
	alive();
	// Capture: "timeupdate" of a player does not go up to the window
	for (const kind of LIFE) window.addEventListener(kind, alive, { capture: true, passive: true });
	const stop = (): void => {
		clearInterval(clock);
		for (const kind of LIFE) window.removeEventListener(kind, alive, { capture: true });
	};
	// A phone that slept wakes up with a late clock, so compare the time itself
	const clock = setInterval(
		() => {
			if (!somebody() || !get(sharedPhone) || working > 0 || Date.now() - touched < quiet) return;
			stop();
			end();
		},
		Math.min(quiet / 4, 5000)
	);
	return stop;
}
