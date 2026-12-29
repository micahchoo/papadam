import { version } from '$app/env';
import { assets, immutable } from '$app/manifest';
import { resolve } from '$app/paths';
import type { AssetPath } from '$app/types';
import { ExpirationPlugin } from 'workbox-expiration';
import { matchPrecache, precacheAndRoute } from 'workbox-precaching';
import { NavigationRoute, registerRoute } from 'workbox-routing';
import { NetworkFirst } from 'workbox-strategies';
import { KEPT_CACHE, openKept } from '#lib/kept-lock.ts';
import { bringPlayer, dropOldPlayers, isLate, isPlayer } from '#lib/late-scripts.ts';
import { ownerOf, personHere, sendWaiting, SYNC_TAG } from '#lib/outbox.ts';

// Every page is the same document. The newest one when the network answers in
// time, else the one that belongs to the saved scripts. Before the precache,
// which would always give the saved one for the front page.
const PAGE = resolve('');
const PATIENCE_SECONDS = 5;

registerRoute(
	new NavigationRoute(
		async ({ request }) => {
			const saved = await matchPrecache(PAGE);
			const late = new Promise<undefined>((resolve) =>
				setTimeout(resolve, PATIENCE_SECONDS * 1000)
			);
			const network = fetch(request);
			try {
				const answer = await (saved ? Promise.race([network, late]) : network);
				if (answer && (answer.status < 500 || !saved)) return answer;
			} catch {
				// No network
			}
			return saved ?? Response.error();
		},
		// These are pages of the server
		{ denylist: [/\/(api|nimda|schema|static)\//] }
	)
);

// No page shows these; the test of the network fetches the cover past every
// cache. A new picture is saved unless it is named here.
const NOT_SAVED: AssetPath[] = [
	'img/Frame 4.png',
	'img/cover.jpg',
	'img/illust.png',
	'img/logo.jpg'
];

precacheAndRoute([
	// The hash in the name is the revision: what the browser already has is used.
	// The browser itself keeps the late ones after their first use.
	...immutable
		.filter(({ path }) => !isLate(path))
		.map(({ path }) => ({ url: PAGE + path, revision: null })),
	{ url: PAGE, revision: version },
	...assets
		.filter(({ path }) => !NOT_SAVED.includes(path))
		.map(({ path }) => ({ url: PAGE + path, revision: version }))
]);

// A kept collection; see keep.ts. Its streams, because a player asks for each piece
// itself, and the script that plays them.
registerRoute(
	({ url }) =>
		url.pathname.startsWith(`${PAGE}kept/file/`) ||
		url.pathname.startsWith(`${PAGE}_app/immutable/`),
	// The script is no secret, but the way to it is the same
	async ({ request }) => (await openKept(request)) ?? fetch(request)
);

declare const self: ServiceWorkerGlobalScope;

// A kept spoken note plays only with the player of the version that is in use.
const player = immutable.find(({ path }) => isPlayer(path));
if (player) {
	const address = PAGE + player.path;
	// Without it the older version, which can play the note, stays in use
	self.addEventListener('install', (event) => {
		event.waitUntil(bringPlayer(KEPT_CACHE, address));
	});
	// Again, for what the older version kept while this one waited
	self.addEventListener('activate', (event) => {
		event.waitUntil(
			bringPlayer(KEPT_CACHE, address).then(() => dropOldPlayers(KEPT_CACHE, address))
		);
	});
}

// The browser wakes this worker when the network is back, also when papadam is
// closed (Chromium only; elsewhere the page sends when it opens).
self.addEventListener('sync', (event) => {
	const sync = event as ExtendableEvent & { tag: string };
	if (sync.tag === SYNC_TAG) sync.waitUntil(sendWaiting());
});

/** A slow answer can arrive when its person has gone, and the next one must not get it */
async function ofPersonHere(request: Request, answer: Response): Promise<Response | null> {
	const person = ownerOf(request.headers.get('Authorization') ?? '');
	const here = person === null || person === (await personHere());
	return here && answer.status === 200 ? answer : null;
}

// What the person saw before, for when the network is away. Not the recordings:
// their links change, so a saved one would never be found again.
registerRoute(
	({ url }) =>
		(url.pathname.startsWith('/api/') && !url.pathname.startsWith('/api/v1/files/')) ||
		url.pathname === '/auth/users/me/' ||
		url.pathname === `${resolve('')}config.json`,
	new NetworkFirst({
		cacheName: 'api-cache',
		networkTimeoutSeconds: PATIENCE_SECONDS,
		// The answer does not depend on headers: the cache is of one person
		matchOptions: { ignoreVary: true },
		plugins: [
			new ExpirationPlugin({ maxEntries: 300, maxAgeSeconds: 30 * 24 * 60 * 60 }),
			{ cacheWillUpdate: ({ request, response }) => ofPersonHere(request, response) },
			// A collection that the person keeps on this device; see keep.ts
			{ handlerDidError: ({ request }) => openKept(request) }
		]
	})
);
