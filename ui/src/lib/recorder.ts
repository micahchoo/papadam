/** Records sound or video with the microphone and camera of this device. */

export type RecordingKind = 'audio' | 'video';

export interface Recording {
	/** For a live picture while the camera runs */
	stream: MediaStream;
	/** The file, however the recording ends; null when it was cancelled or is empty */
	finished: Promise<File | null>;
	/** Nothing is recorded until resume(); the file stays one */
	pause: () => void;
	resume: () => void;
	/** The loudest moment since the last call, 0 to 1; null when this browser cannot tell */
	peak: () => number | null;
	stop: () => void;
	cancel: () => void;
}

export type RecordingProblem = 'not_allowed' | 'no_device' | 'failed';

/** False on old browsers, and on a page without https: browsers then hide the microphone. */
export function canRecord(): boolean {
	return (
		typeof MediaRecorder !== 'undefined' &&
		typeof navigator !== 'undefined' &&
		typeof (navigator.mediaDevices as MediaDevices | undefined)?.getUserMedia === 'function'
	);
}

/** A phone on a page without https: its own recorder and camera can still give a file */
export function canAskPhone(): boolean {
	return (
		!canRecord() && typeof matchMedia === 'function' && matchMedia('(pointer: coarse)').matches
	);
}

export function problemOf(error: unknown): RecordingProblem {
	const name = error instanceof Error || error instanceof DOMException ? error.name : '';
	if (name === 'NotAllowedError' || name === 'SecurityError') return 'not_allowed';
	if (name === 'NotFoundError' || name === 'NotReadableError') return 'no_device';
	return 'failed';
}

/** An older iPhone cannot play webm, which other browsers record by default. */
function playableEverywhere(kind: RecordingKind): MediaRecorderOptions {
	const mimeType =
		kind === 'audio' ? 'audio/mp4;codecs=mp4a.40.2' : 'video/mp4;codecs=avc1.42E01E,mp4a.40.2';
	return MediaRecorder.isTypeSupported(mimeType) ? { mimeType } : {};
}

function fileFrom(chunks: Blob[], kind: RecordingKind, mimeType: string): File {
	// Without "codecs=…": the server decides by the plain type
	const type = mimeType.split(';')[0]?.trim() || `${kind}/webm`;
	const container = type.split('/')[1] ?? 'webm';
	const ending = kind === 'audio' && container === 'mp4' ? 'm4a' : container;
	const stamp = new Date().toISOString().slice(0, 19).replace(/[T:]/g, '-');
	return new File(chunks, `recording-${stamp}.${ending}`, { type });
}

/** Reads how loud the microphone is, next to the recorder. */
function meter(stream: MediaStream): { peak: () => number | null; close: () => void } {
	if (typeof AudioContext === 'undefined') return { peak: () => null, close: () => undefined };
	const context = new AudioContext();
	const analyser = context.createAnalyser();
	analyser.fftSize = 2048;
	context.createMediaStreamSource(stream).connect(analyser);
	const samples = new Uint8Array(analyser.fftSize);
	return {
		peak: () => {
			analyser.getByteTimeDomainData(samples);
			// 128 is silence
			return context.state === 'running'
				? Math.max(...samples.map((s) => Math.abs(s - 128))) / 127
				: null;
		},
		close: () => void context.close()
	};
}

export type SoundAdvice = 'quiet' | 'loud' | null;

const LOOKS = 20;
/** What to tell a person who records; *peaks* are the latest looks, about 5 a second */
export function adviceFor(peaks: number[]): SoundAdvice {
	const latest = peaks.slice(-LOOKS);
	// One bang of a door is no reason to start again
	if (latest.filter((p) => p >= 0.98).length >= 3) return 'loud';
	// A pause between two sentences is not a quiet recording
	if (latest.length === LOOKS && Math.max(...latest) < 0.06) return 'quiet';
	return null;
}

export async function startRecording(kind: RecordingKind): Promise<Recording> {
	const stream = await navigator.mediaDevices.getUserMedia({
		audio: true,
		...(kind === 'video' ? { video: { facingMode: 'environment' } } : {})
	});
	const release = (): void => stream.getTracks().forEach((t) => t.stop());

	let recorder: MediaRecorder;
	try {
		recorder = new MediaRecorder(stream, playableEverywhere(kind));
	} catch (error) {
		release();
		throw error;
	}
	// A phone that goes to sleep ends the recording. Not every browser can prevent it.
	const lock = await navigator.wakeLock?.request('screen').catch(() => null);

	const sound = meter(stream);
	const chunks: Blob[] = [];
	let cancelled = false;
	const finished = new Promise<File | null>((resolve) => {
		recorder.ondataavailable = (e) => {
			if (e.data.size > 0) chunks.push(e.data);
		};
		recorder.onstop = () => {
			release();
			sound.close();
			void lock?.release();
			resolve(cancelled || chunks.length === 0 ? null : fileFrom(chunks, kind, recorder.mimeType));
		};
	});
	recorder.start(1_000);

	const stop = (): void => {
		if (recorder.state !== 'inactive') recorder.stop();
	};
	return {
		stream,
		finished,
		pause: () => {
			if (recorder.state === 'recording') recorder.pause();
		},
		resume: () => {
			if (recorder.state === 'paused') recorder.resume();
		},
		peak: sound.peak,
		stop,
		cancel: () => {
			cancelled = true;
			stop();
		}
	};
}
