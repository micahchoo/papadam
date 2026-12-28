/**
 * Large scripts that few visits need, so no phone gets them in advance.
 * vite.config.js gives them these names, and the service worker looks for them:
 * tests/late-in-build.ts fails when the two no longer agree. No page code here.
 */

/** hls.js, which plays streams */
export const PLAYER = 'player';
/** Each file of messages/, for the page where people correct a language */
export const SENTENCES = 'sentences';

/** The hash that ends the name is new with each new content */
export const isPlayer = (address: string): boolean => address.includes(`/chunks/${PLAYER}.`);
const isSentences = (address: string): boolean => address.includes(`/chunks/${SENTENCES}-`);

export const isLate = (address: string): boolean => isPlayer(address) || isSentences(address);

export const hasStream = (kept: readonly Request[]): boolean =>
	kept.some(({ url }) => url.endsWith('.m3u8'));

/**
 * A new version of papadam can ask for a player with a new name. Bring it while
 * there is a network, when something is kept that needs it. Fails without a network.
 */
export async function bringPlayer(cacheName: string, player: string): Promise<void> {
	if (!(await caches.has(cacheName))) return;
	const cache = await caches.open(cacheName);
	if (hasStream(await cache.keys()) && !(await cache.match(player))) await cache.add(player);
}

/** Only when no page of the older version is open: that one still asks for its own */
export async function dropOldPlayers(cacheName: string, player: string): Promise<void> {
	if (!(await caches.has(cacheName))) return;
	const cache = await caches.open(cacheName);
	for (const request of await cache.keys())
		if (isPlayer(request.url) && !request.url.endsWith(player)) await cache.delete(request);
}
