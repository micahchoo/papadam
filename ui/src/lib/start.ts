/**
 * The start of the app: who is this, and how does the site look?
 *
 * A phone that was here before begins with the answers of the last visit, which
 * the service worker saved, and asks the server behind the page. Else a page
 * waits for the server: drawn too early it would send a person who is logged in
 * to the login page.
 */

import { get } from 'svelte/store';
import type { Writable } from 'svelte/store';
import {
	ANSWERS_CACHE,
	auth,
	beginWithSite,
	ME,
	siteConfigAgain,
	siteConfigUrl,
	UICONFIG
} from '#lib/api.ts';
import type { Me, SiteConfig, UIConfig } from '#lib/api.ts';
import { getConfig, loadConfig, loadUIConfig } from '#lib/config.ts';
import { siteLanguage } from '#lib/language.ts';
import { ownerOf } from '#lib/outbox.ts';
import { currentUser, uiConfig } from '#lib/stores.ts';

interface LastVisit {
	/** Null: the address of the server is part of the app */
	site: SiteConfig | null;
	look: UIConfig;
	me: Me | null;
}

/** Gives control back when a page can be drawn */
export async function start(): Promise<void> {
	const token = localStorage.getItem('access_token');
	const last = await lastVisit(token);
	if (last?.site) beginWithSite(last.site);
	await loadConfig();
	if (!last) return askServer(token);

	// After the page, which needs its own answers first: a browser opens few
	// connections to a server without HTTP/2. Arranged before the saved answers are
	// used: if a new version cannot read an old one, the next visit has a new one.
	setTimeout(() => {
		void askServer(token);
		if (last.site) void followSite(last.site);
	});
	currentUser.set(last.me);
	uiConfig.set(last.look);
	show(last.look);
}

async function askServer(token: string | null): Promise<void> {
	await Promise.all([
		token &&
			replace(currentUser, async () => {
				try {
					return (await auth.me()).data;
				} catch {
					// No network: keep the login. A refused one is already forgotten in api.ts
					return null;
				}
			}),
		replace(uiConfig, loadUIConfig, show)
	]);
}

// ── The last visit ────────────────────────────────────────────────────────────

async function lastVisit(token: string | null): Promise<LastVisit | null> {
	const inApp = Boolean(import.meta.env['VITE_API_URL']);
	const site = inApp ? null : await saved<SiteConfig>(siteConfigUrl());
	if (!inApp && !site) return null;

	const server = (site?.API_URL ?? getConfig().apiUrl).replace(/\/+$/, '');
	const [look, me] = await Promise.all([
		saved<UIConfig>(server + UICONFIG),
		token ? saved<Me>(server + ME) : null
	]);
	if (!look) return null;
	// On a shared phone the answer can be that of the person before
	if (token && (!me || String(me.id) !== ownerOf(token))) return null;
	return { site, look, me };
}

async function saved<T extends object>(url: string): Promise<T | null> {
	try {
		const found = await caches.match(url, { cacheName: ANSWERS_CACHE, ignoreVary: true });
		const answer: unknown = await found?.json();
		return typeof answer === 'object' ? (answer as T | null) : null;
	} catch {
		// A browser without this store, or something else than an answer
		return null;
	}
}

// ── The answers of the server ─────────────────────────────────────────────────

/** Only a real change: with each new value the pages ask the server again */
async function replace<T>(
	store: Writable<T | null>,
	ask: () => Promise<T | null>,
	then?: (value: T) => void
): Promise<void> {
	const before = get(store);
	const now = await ask();
	// What a page put there meanwhile, for example after a login, is newer
	if (now === null || get(store) !== before) return;
	if (JSON.stringify(now) === JSON.stringify(before)) return;
	store.set(now);
	then?.(now);
}

function show(look: UIConfig): void {
	siteLanguage(look.language);
	const root = document.documentElement;
	root.style.setProperty('--brand-primary', look.primary_color);
	root.style.setProperty('--brand-accent', look.accent_color);
	root.style.setProperty('--font-scale', String(look.font_scale));
	root.dataset['profile'] = look.profile;
	root.dataset['colorScheme'] = look.color_scheme;
	if (look.voice_enabled) root.dataset['voice'] = 'true';
	else delete root.dataset['voice'];
}

/** The server can have moved since the last visit: then this page asked the old address */
async function followSite(last: SiteConfig): Promise<void> {
	const now = await siteConfigAgain();
	if (!now) return;
	await loadConfig();
	if ((now.API_URL ?? '') === (last.API_URL ?? '') || !mayOpenAgain()) return;
	try {
		// The service worker does this too, but perhaps after the page opens again
		const answers = await caches.open(ANSWERS_CACHE);
		await answers.put(siteConfigUrl(), new Response(JSON.stringify(now)));
	} catch {
		return;
	}
	window.location.reload();
}

/**
 * Never twice in a row, and not when the person already does something here. The
 * next request goes to the new address in any case.
 */
function mayOpenAgain(): boolean {
	const [opened] = performance.getEntriesByType('navigation') as PerformanceNavigationTiming[];
	const touched = (navigator as { userActivation?: UserActivation }).userActivation?.hasBeenActive;
	return opened !== undefined && opened.type !== 'reload' && !touched;
}
