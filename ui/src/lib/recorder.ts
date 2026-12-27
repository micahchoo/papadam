/** Records sound or video with the microphone and camera of this device. */

export type RecordingKind = 'audio' | 'video';

export interface Recording {
	/** For a live picture while the camera runs */
	stream: MediaStream;
	/** The file, however the recording ends; null when it was cancelled or is empty */
	finished: Promise<File | null>;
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

export function problemOf(error: unknown): RecordingProblem {
	const name = error instanceof Error || error instanceof DOMException ? error.name : '';
	if (name === 'NotAllowedError' || name === 'SecurityError') return 'not_allowed';
	if (name === 'NotFoundError' || name === 'NotReadableError') return 'no_device';
	return 'failed';
}

/** An older iPhone cannot play webm, which other browsers record by default. */
function playableEverywhere(kind: RecordingKind): MediaRecorderOptions {
	const mimeType = kind === 'audio' ? 'audio/mp4;codecs=mp4a.40.2' : 'video/mp4;codecs=avc1.42E01E,mp4a.40.2';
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

	const chunks: Blob[] = [];
	let cancelled = false;
	const finished = new Promise<File | null>((resolve) => {
		recorder.ondataavailable = (e) => {
			if (e.data.size > 0) chunks.push(e.data);
		};
		recorder.onstop = () => {
			release();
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
		stop,
		cancel: () => {
			cancelled = true;
			stop();
		}
	};
}
