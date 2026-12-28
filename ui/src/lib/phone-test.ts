/** Can this phone do the work? Each test gives a finding; the page says what to do. */

import { asset } from '$app/paths';
import { canRecord, startRecording } from '#lib/recorder.ts';

export type MicFinding = { is: 'good' | 'quiet'; file: File } | { is: 'cannot' };
export type SpaceFinding = { is: 'good' | 'bad'; mb: number } | { is: 'unknown' };
export type NetFinding = 'good' | 'slow' | 'bad' | 'none';
export type AwayFinding = 'good' | 'bad' | 'cannot';

const LISTEN_MS = 4_000;
/** The recorder warns below the same loudness */
const HEARD = 0.06;
/** A long recording, and room for the pages */
const ENOUGH_MB = 200;
/** Kilobits each second: the middle size of a video, and the smallest sound with some room */
const VIDEO = 1_500;
const SOUND = 100;
const PATIENCE_MS = 12_000;

export async function testMicrophone(listen = LISTEN_MS): Promise<MicFinding> {
	if (!canRecord()) return { is: 'cannot' };
	let recording;
	try {
		recording = await startRecording('audio');
	} catch {
		return { is: 'cannot' };
	}
	let loudest = 0;
	let looked = false;
	const clock = setInterval(() => {
		const now = recording.peak();
		if (now === null) return;
		looked = true;
		loudest = Math.max(loudest, now);
	}, 100);
	setTimeout(recording.stop, listen);
	const file = await recording.finished;
	clearInterval(clock);
	if (!file) return { is: 'cannot' };
	// A browser that cannot measure it still gives the file to listen to
	return { is: looked && loudest < HEARD ? 'quiet' : 'good', file };
}

export async function testSpace(): Promise<SpaceFinding> {
	const { quota, usage = 0 } =
		(await (navigator.storage as StorageManager | undefined)
			?.estimate?.()
			.catch(() => undefined)) ?? {};

	if (quota === undefined) return { is: 'unknown' };
	const mb = Math.floor((quota - usage) / 1_000_000);
	return { is: mb < ENOUGH_MB ? 'bad' : 'good', mb };
}

/** Fetch a picture of the front page, about 150 kB, and look at the clock */
export async function testNetwork(patience = PATIENCE_MS): Promise<NetFinding> {
	const began = performance.now();
	try {
		// The new address goes past everything that is kept on the phone
		const answer = await fetch(`${asset('img/cover.jpg')}?test=${Date.now()}`, {
			cache: 'no-store',
			signal: AbortSignal.timeout(patience)
		});

		if (!answer.ok) return 'none';
		const bits = (await answer.arrayBuffer()).byteLength * 8;
		const speed = bits / Math.max(performance.now() - began, 1);
		return speed >= VIDEO ? 'good' : speed >= SOUND ? 'slow' : 'bad';
	} catch {
		return performance.now() - began >= patience * 0.9 ? 'bad' : 'none';
	}
}

export async function testAway(): Promise<AwayFinding> {
	if (!('serviceWorker' in navigator)) return 'cannot';
	return (await navigator.serviceWorker.getRegistration())?.active ? 'good' : 'bad';
}
