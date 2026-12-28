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

export async function saveTokens(access: string, refresh?: string): Promise<void> {
	try {
		await (await db()).put('tokens', access, 'access');
		if (refresh !== undefined) await (await db()).put('tokens', refresh, 'refresh');
	} catch {
		// No storage in this browser: then nothing can wait here
	}
}

export async function forgetTokens(): Promise<void> {
	try {
		for (const key of ['access', 'refresh'] as const) await (await db()).delete('tokens', key);
		indexedDB.deleteDatabase('papadam-auth'); // where they were before December 2026
	} catch {
		// Nothing was saved
	}
}

/** The person of a token */
function ownerOf(token: string | undefined): string | null {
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

// ── Only on Wi-Fi ─────────────────────────────────────────────────────────────

type Connection = EventTarget & { type?: string };
/** Only Chromium on a phone tells what kind of network it is */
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

async function newAccess(url: string): Promise<string | null> {
	const store = await db();
	const refresh = await store.get('tokens', 'refresh');
	if (!refresh) return null;
	const answer = await fetch(new URL('/auth/jwt/refresh/', url), {
		method: 'POST',
		headers: { 'Content-Type': 'application/json' },
		body: JSON.stringify({ refresh })
	});
	if (!answer.ok) return null;
	const { access } = (await answer.json()) as { access: string };
	await store.put('tokens', access, 'access');
	return access;
}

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
	const answer = await post((await (await db()).get('tokens', 'access')) ?? '');
	if (answer.status !== 401) return answer;
	const access = await newAccess(thing.url);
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
		typeof navigator !== 'undefined' && 'locks' in navigator
			? navigator.locks.request(CHANGED, () => sendAll(again)).then(() => undefined)
			: sendAll(again)
	).finally(() => (busy = null));
	return busy;
}
