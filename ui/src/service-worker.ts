/// <reference types="@sveltejs/kit" />
/// <reference no-default-lib="true"/>
/// <reference lib="esnext" />
/// <reference lib="webworker" />

import { base, build, files, version } from '$service-worker';
import { ExpirationPlugin } from 'workbox-expiration';
import { matchPrecache, precacheAndRoute } from 'workbox-precaching';
import { NavigationRoute, registerRoute } from 'workbox-routing';
import { NetworkFirst } from 'workbox-strategies';
import { sendWaiting, SYNC_TAG } from './lib/outbox';

// Every page is the same document. The newest one when the network answers in
// time, else the one that belongs to the saved scripts. Before the precache,
// which would always give the saved one for the front page.
const PAGE = `${base}/`;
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

precacheAndRoute([PAGE, ...build, ...files].map((url) => ({ url, revision: version })));

// The browser wakes this worker when the network is back, also when papadam is
// closed (Chromium only; elsewhere the page sends when it opens).
declare const self: ServiceWorkerGlobalScope;

self.addEventListener('sync', (event) => {
	const sync = event as ExtendableEvent & { tag: string };
	if (sync.tag === SYNC_TAG) sync.waitUntil(sendWaiting());
});

// What the person saw before, for when the network is away. Not the recordings:
// their links change, so a saved one would never be found again.
registerRoute(
	({ url }) =>
		(url.pathname.startsWith('/api/') && !url.pathname.startsWith('/api/v1/files/')) ||
		url.pathname === '/auth/users/me/' ||
		url.pathname === '/config.json',
	new NetworkFirst({
		cacheName: 'api-cache',
		networkTimeoutSeconds: PATIENCE_SECONDS,
		// The answer does not depend on headers: the cache is of one person
		matchOptions: { ignoreVary: true },
		plugins: [
			new ExpirationPlugin({ maxEntries: 300, maxAgeSeconds: 30 * 24 * 60 * 60 }),
			// A collection that the person keeps on this device; see keep.ts
			{ handlerDidError: ({ request }) => caches.match(request, { cacheName: 'kept' }) }
		]
	})
);
