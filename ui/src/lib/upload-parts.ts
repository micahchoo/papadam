/**
 * Sends a large file in parts. A broken connection loses one part and not the
 * file: it waits for the network and goes on. When the page was closed, the same
 * file goes on from where it stopped. The server side is common/uploads.py.
 */

import { isAxiosError, uploads } from '#lib/api.ts';
import type { PartialUpload } from '#lib/api.ts';

/** Smaller files go in one request: parts would only make them slower */
export const WORTH_PARTS = 2 * 1024 * 1024;

export interface Progress {
	/** From 0 to 1 */
	share: number;
	/** The network is away; it tries again by itself */
	waiting: boolean;
	/** The person wants to send it on Wi-Fi, and this is not */
	wifi?: boolean;
}

/** The same file gives the same key, also after the page was closed */
const keyOf = (file: File): string =>
	`papadam:upload:${file.name}:${file.size}:${file.lastModified}`;

function remembered(file: File): string | null {
	try {
		return localStorage.getItem(keyOf(file));
	} catch {
		return null;
	}
}

function remember(file: File, id: string): void {
	try {
		localStorage.setItem(keyOf(file), id);
	} catch {
		// Then it only cannot go on after the page is closed
	}
}

export function forgetUpload(file: File): void {
	try {
		localStorage.removeItem(keyOf(file));
	} catch {
		// Nothing was remembered
	}
}

/** Trouble that goes away by itself: no network, a busy or a restarting server */
function passes(err: unknown): boolean {
	if (!isAxiosError(err) || err.code === 'ERR_CANCELED') return false;
	const status = err.response?.status;
	return status === undefined || status === 429 || status >= 500;
}

/** Until the network is back, or for the given time */
function pause(ms: number, signal: AbortSignal): Promise<void> {
	return new Promise((resolve) => {
		const done = () => {
			clearTimeout(timer);
			window.removeEventListener('online', done);
			signal.removeEventListener('abort', done);
			resolve();
		};
		const timer = setTimeout(done, ms);
		window.addEventListener('online', done);
		signal.addEventListener('abort', done);
	});
}

/** Do it again until it works, the person stops it, or the server says no. */
export async function untilItWorks<T>(
	action: () => Promise<T>,
	signal: AbortSignal,
	onwait: (waiting: boolean) => void
): Promise<T> {
	for (let wait = 1_000; ; wait = Math.min(wait * 2, 30_000)) {
		signal.throwIfAborted();
		try {
			const result = await action();
			onwait(false);
			return result;
		} catch (err) {
			if (!passes(err)) throw err;
			onwait(true);
			await pause(wait, signal);
		}
	}
}

async function begin(file: File): Promise<PartialUpload> {
	const known = remembered(file);
	if (known) {
		try {
			return (await uploads.get(known)).data;
		} catch (err) {
			// Too old, finished, or of another person: then it starts anew
			if (!isAxiosError(err) || err.response?.status !== 404) throw err;
		}
	}
	const { data } = await uploads.start({
		name: file.name,
		content_type: file.type,
		size: file.size
	});
	remember(file, data.id);
	return data;
}

/** Returns the id that makes a recording of the file. */
export async function sendInParts(
	file: File,
	signal: AbortSignal,
	onprogress: (progress: Progress) => void
): Promise<string> {
	const progress: Progress = { share: 0, waiting: false };
	const tell = (change: Partial<Progress>) => onprogress(Object.assign(progress, change));
	const retry = <T>(action: () => Promise<T>) =>
		untilItWorks(action, signal, (waiting) => tell({ waiting }));

	const upload = await retry(() => begin(file));
	const received = new Set(upload.received);
	const count = Math.ceil(file.size / upload.part_size);
	for (let number = 0; number < count; number++) {
		if (received.has(number)) continue;
		const part = file.slice(number * upload.part_size, (number + 1) * upload.part_size);
		tell({ share: received.size / count });
		await retry(() =>
			uploads.sendPart(upload.id, number, part, signal, (sent) =>
				tell({ share: (received.size + sent) / count, waiting: false })
			)
		);
		received.add(number);
	}
	tell({ share: 1 });
	return upload.id;
}
