/**
 * What could not be sent yet: recordings and notes. They stay on this device until
 * the server has them, or until the person throws them away. The page and the
 * service worker both send from here, so this file must not use the page.
 */

import { openDB } from 'idb';
import type { DBSchema, IDBPDatabase } from 'idb';

export interface Waiting {
	/** Also the uuid of what the server makes of it, so that it is made only once */
	id: string;
	kind: 'recording' | 'note';
	name: string;
	url: string;
	fields: [string, string | File][];
	at: number;
	/** Phones are shared: each thing goes out under the name of who made it */
	owner: string;
	/** The server said no. Trying again by itself would not help. */
	refused?: true;
}

interface Store extends DBSchema {
	waiting: { key: string; value: Waiting };
	/** The service worker cannot read localStorage. 'wifi' is a choice of this phone. */
	tokens: { key: 'access' | 'refresh' | 'wifi'; value: string };
}

export const SYNC_TAG = 'outbox';
const CHANGED = 'papadam-outbox';

/** The thing is safe on this device. It is not an error to show, and not to be sent again. */
export class WaitsInOutbox extends Error {
	constructor() {
		super('[dev] it waits in the outbox');
	}
}

let opened: Promise<IDBPDatabase<Store>> | null = null;
function db(): Promise<IDBPDatabase<Store>> {
	opened ??= openDB<Store>('papadam-outbox', 1, {
		upgrade(made) {
			made.createObjectStore('waiting', { keyPath: 'id' });
			made.createObjectStore('tokens');
		}
	});
	return opened;
}

// ── Tokens ────────────────────────────────────────────────────────────────────

export async function saveTokens(access: string, refresh: string): Promise<void> {
	try {
		const { store, done } = (await db()).transaction('tokens', 'readwrite');
		await Promise.all([store.put(access, 'access'), store.put(refresh, 'refresh'), done]);
	} catch {
		// No storage in this browser: then nothing can wait here
	}
}

/** False: the service worker may still know the person */
export async function forgetTokens(): Promise<boolean> {
	try {
		for (const key of ['access', 'refresh'] as const) await (await db()).delete('tokens', key);
		indexedDB.deleteDatabase('papadam-auth'); // where they were before December 2026
		return true;
	} catch {
		return false;
	}
}

/** The person of a token */
export function ownerOf(token: string | undefined): string | null {
	try {
		const middle = (token ?? '').split('.')[1] ?? '';
		const about = JSON.parse(atob(middle.replace(/-/g, '+').replace(/_/g, '/'))) as {
			user_id?: string | number;
		};
		return about.user_id === undefined ? null : String(about.user_id);
	} catch {
		return null;
	}
}

interface Login {
	access: string;
	refresh: string;
}

/** The service worker has none */
const pageStorage = (): Storage | undefined => (self as { localStorage?: Storage }).localStorage;

function loginOfPage(): Login | null {
	const access = pageStorage()?.getItem('access_token');
	const refresh = pageStorage()?.getItem('refresh_token');
	return access && refresh ? { access, refresh } : null;
}

async function sharedLogin(): Promise<Login | null> {
	try {
		const store = await db();
		const access = await store.get('tokens', 'access');
		const refresh = await store.get('tokens', 'refresh');
		return access && refresh ? { access, refresh } : null;
	} catch {
		return null;
	}
}

/**
 * The person of the stored login, also when it has expired: without a network nobody
 * can renew it. Null when nobody is logged in, or when page and service worker disagree.
 */
export async function personHere(): Promise<string | null> {
	const person = ownerOf((await sharedLogin())?.access);
	const page = pageStorage();
	return !page || ownerOf(page.getItem('access_token') ?? '') === person ? person : null;
}

/** The newest first: the service worker can write only the shared one */
async function logins(): Promise<Login[]> {
	const page = loginOfPage();
	const shared = await sharedLogin();
	const samePerson = !page || ownerOf(page.access) === ownerOf(shared?.access);
	return [samePerson ? shared : null, page].filter((login) => login !== null);
}

/** At the start of the app: a login from before the shared store, or one it could not take */
export async function shareLogin(): Promise<void> {
	const page = loginOfPage();
	if (page && (await logins()).length < 2) await saveTokens(page.access, page.refresh);
}

const hasLocks = (): boolean => typeof navigator !== 'undefined' && 'locks' in navigator;
/** Without locks another page may be just about to store the answer to the same question */
const OTHER_PAGE_MS = 1000;

async function renew(refused: string, ask: AskNewTokens): Promise<string | null> {
	const [newest] = await logins();
	if (newest && newest.access !== refused) {
		// Somebody else did it already. If this one ended too, the next call renews it.
		if (loginOfPage()) pageStorage()?.setItem('access_token', newest.access);
		return newest.access;
	}
	const tried = new Set<string>();
	const next = async (): Promise<Login | undefined> =>
		(await logins()).find(({ refresh }) => !tried.has(refresh));
	for (;;) {
		let login = await next();
		if (!login && tried.size > 0 && !hasLocks()) {
			await new Promise((resolve) => setTimeout(resolve, OTHER_PAGE_MS));
			login = await next();
		}
		if (!login) return null;
		const { refresh } = login;
		tried.add(refresh);
		const fresh = await ask(refresh);
		// The person may have logged out while the server answered
		if (!fresh || !(await logins()).some((now) => now.refresh === refresh)) continue;
		const following = fresh.refresh ?? refresh;
		if (loginOfPage()) {
			pageStorage()?.setItem('access_token', fresh.access);
			pageStorage()?.setItem('refresh_token', following);
		}
		await saveTokens(fresh.access, following);
		return fresh.access;
	}
}

/** Sends a refresh token; null when the server refuses it, and throws when it cannot tell */
export type AskNewTokens = (
	refresh: string
) => Promise<{ access: string; refresh?: string } | null>;

const renewing = new Map<string, Promise<string | null>>();

/**
 * A new access token in place of the refused one; null when the login is over. The
 * server takes each refresh token only once, so all requests, pages and the service
 * worker take turns, and use what another one got.
 */
export function renewAccess(refused: string, ask: AskNewTokens): Promise<string | null> {
	let result = renewing.get(refused);
	if (!result) {
		const work = (): Promise<string | null> => renew(refused, ask);
		result = (
			hasLocks() ? navigator.locks.request('papadam-login', work).then((access) => access) : work()
		).finally(() => renewing.delete(refused));
		renewing.set(refused, result);
	}
	return result;
}

// ── Only on Wi-Fi ─────────────────────────────────────────────────────────────

type Connection = EventTarget & { type?: string; saveData?: boolean };
/** Only Chromium has it, and only on a phone it tells what kind of network this is */
export const connection = (): Connection | undefined =>
	(navigator as Navigator & { connection?: Connection }).connection;
export const knowsWifi = (): boolean => connection()?.type !== undefined;

export async function onlyOnWifi(): Promise<boolean> {
	try {
		return (await (await db()).get('tokens', 'wifi')) === '1';
	} catch {
		return false;
	}
}

export async function setOnlyOnWifi(on: boolean): Promise<void> {
	if (on) await (await db()).put('tokens', '1', 'wifi');
	else await (await db()).delete('tokens', 'wifi');
	tellAll();
}

export const onMobileData = (): boolean => connection()?.type === 'cellular';
/** A recording must not go out now */
export const waitsForWifi = async (): Promise<boolean> => onMobileData() && (await onlyOnWifi());

// ── The list ──────────────────────────────────────────────────────────────────

/** crypto.randomUUID exists only at https addresses */
export function newId(): string {
	const b = crypto.getRandomValues(new Uint8Array(16));
	b[6] = ((b[6] ?? 0) & 0x0f) | 0x40;
	b[8] = ((b[8] ?? 0) & 0x3f) | 0x80;
	const hex = [...b].map((n) => n.toString(16).padStart(2, '0')).join('');
	return hex.replace(/^(.{8})(.{4})(.{4})(.{4})/, '$1-$2-$3-$4-');
}

/** Trouble that goes away by itself: a login that ended, a busy or a restarting server */
export const comesBack = (status: number): boolean =>
	status === 401 || status === 408 || status === 429 || status >= 500;

/** Tells this page, the other pages and the service worker */
function tellAll(sent?: Waiting): void {
	if (typeof BroadcastChannel === 'undefined') return;
	const channel = new BroadcastChannel(CHANGED);
	channel.postMessage(sent ? { kind: sent.kind } : null);
	channel.close();
}

/** Calls back at each change; with the kind when something arrived at the server. */
export function onOutboxChange(callback: (arrived: Waiting['kind'] | null) => void): () => void {
	if (typeof BroadcastChannel === 'undefined') return () => undefined;
	const channel = new BroadcastChannel(CHANGED);
	channel.onmessage = ({ data }: MessageEvent<{ kind: Waiting['kind'] } | null>) =>
		callback(data?.kind ?? null);
	return () => channel.close();
}

export async function putInOutbox(
	kind: Waiting['kind'],
	url: string,
	form: FormData
): Promise<void> {
	const store = await db();
	const text = (field: string): string => {
		const value = form.get(field);
		return typeof value === 'string' ? value : '';
	};
	const owner = ownerOf(await store.get('tokens', 'access'));
	if (owner === null) throw new Error('[dev] nobody is logged in');
	await store.put('waiting', {
		id: text('uuid'),
		kind,
		name: text(kind === 'recording' ? 'name' : 'annotation_text'),
		url: new URL(url, self.location.href).href,
		fields: [...form.entries()],
		at: Date.now(),
		owner
	});
	tellAll();
}

/** What this person has waiting, the oldest first */
export async function waitingThings(): Promise<Waiting[]> {
	try {
		const store = await db();
		const me = ownerOf(await store.get('tokens', 'access'));
		return (await store.getAll('waiting'))
			.filter((w) => w.owner === me)
			.sort((a, b) => a.at - b.at);
	} catch {
		return [];
	}
}

/** For ever: it is nowhere else */
export async function throwAway(id: string): Promise<void> {
	await (await db()).delete('waiting', id);
	tellAll();
}

// ── Sending ───────────────────────────────────────────────────────────────────

const askAt =
	(url: string): AskNewTokens =>
	async (refresh) => {
		const answer = await fetch(new URL('/auth/jwt/refresh/', url), {
			method: 'POST',
			headers: { 'Content-Type': 'application/json' },
			body: JSON.stringify({ refresh })
		});
		if (answer.status === 401) return null;
		if (!answer.ok) throw new Error(`[dev] ${answer.status}: no new token now`);
		return (await answer.json()) as { access: string; refresh?: string };
	};

async function send(thing: Waiting): Promise<Response> {
	const post = (token: string): Promise<Response> => {
		const body = new FormData();
		for (const [name, value] of thing.fields) body.append(name, value);
		return fetch(thing.url, {
			method: 'POST',
			headers: { Authorization: `Bearer ${token}` },
			body
		});
	};
	const token = (await (await db()).get('tokens', 'access')) ?? '';
	const answer = await post(token);
	if (answer.status !== 401) return answer;
	const access = await renewAccess(token, askAt(thing.url));
	return access ? post(access) : answer;
}

async function sendAll(again: boolean): Promise<void> {
	for (const thing of await waitingThings()) {
		if (thing.refused && !again) continue;
		// Asked again at each thing: a person walks out of the Wi-Fi meanwhile
		if (thing.kind === 'recording' && !again && (await waitsForWifi())) continue;
		const answer = await send(thing);
		if (answer.ok) {
			await (await db()).delete('waiting', thing.id);
			tellAll(thing);
		} else if (comesBack(answer.status)) {
			throw new Error(`[dev] ${answer.status}: later`);
		} else {
			await (await db()).put('waiting', { ...thing, refused: true });
			tellAll();
		}
	}
}

let busy: Promise<void> | null = null;

/**
 * Sends everything that waits; throws when it has to wait longer. again: the person
 * asked, so also try what the server refused before, and do not wait for Wi-Fi. Only one page or worker sends at a time.
 */
export function sendWaiting(again = false): Promise<void> {
	busy ??= (
		hasLocks()
			? navigator.locks.request(CHANGED, () => sendAll(again)).then(() => undefined)
			: sendAll(again)
	).finally(() => (busy = null));
	return busy;
}
