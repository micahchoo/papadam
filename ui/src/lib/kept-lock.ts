/**
 * Whose the kept collections are. They open only for the person who kept them, also
 * when that login has expired without a network. When the login is lost they stay on
 * the phone, locked. The page and the service worker both ask here. No answer means
 * locked. The files are not encrypted: this is a door, not a safe.
 */

import { resolve } from '$app/paths';
import { personHere } from '#lib/outbox.ts';

/** Not the name from before: a service worker of an older version would open it for anybody */
export const KEPT_CACHE = 'kept-by-person';
/** From before December 2026, with no owner, so nothing in it opens; keep.ts takes its files over */
export const OWNERLESS_CACHE = 'kept';
const OWNER = `${resolve('')}kept/owner`;

export const canKeep = (): boolean => typeof caches !== 'undefined';

async function owner(): Promise<string | null> {
	if (!canKeep()) return null;
	return (await (await caches.match(OWNER, { cacheName: KEPT_CACHE }))?.text()) ?? null;
}

/** What is kept at this address, if it belongs to the person who is logged in */
export async function openKept(request: RequestInfo): Promise<Response | undefined> {
	const person = await personHere();
	if (person === null || (await owner()) !== person) return undefined;
	return caches.match(request, { cacheName: KEPT_CACHE, ignoreVary: true });
}

/** Something is kept here, and nobody is logged in who could open it */
export const keptWaits = async (): Promise<boolean> =>
	(await owner()) !== null && (await personHere()) === null;

/** The place where this person keeps things. What another person kept is erased. */
export async function keptOfPerson(): Promise<Cache> {
	const person = await personHere();
	if (person === null) throw new Error('[dev] nobody is logged in');
	await eraseKeptOfOthers(person);
	const cache = await caches.open(KEPT_CACHE);
	await cache.put(OWNER, new Response(person));
	return cache;
}

export async function eraseKeptOfOthers(person: string | null): Promise<void> {
	if (canKeep() && (person === null || (await owner()) !== person)) await caches.delete(KEPT_CACHE);
}

export async function eraseKept(): Promise<void> {
	if (canKeep()) await Promise.all([KEPT_CACHE, OWNERLESS_CACHE].map((n) => caches.delete(n)));
}
