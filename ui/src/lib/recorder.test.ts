import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { adviceFor, canRecord, problemOf, startRecording } from './recorder';
import { fakeMicrophone } from '../../tests/mocks/microphone';

let mic: ReturnType<typeof fakeMicrophone>;
beforeEach(() => (mic = fakeMicrophone()));
afterEach(() => vi.unstubAllGlobals());

describe('startRecording', () => {
	it('gives one file with a plain type, and lets go of the microphone', async () => {
		mic.mimeType = 'audio/webm;codecs=opus';
		const recording = await startRecording('audio');
		mic.speak('one');
		mic.speak('two');
		recording.stop();
		const file = await recording.finished;
		expect(file?.type).toBe('audio/webm');
		expect(file?.name).toMatch(/\.webm$/);
		expect(file?.size).toBe('onetwo'.length);
		expect(mic.isOn()).toBe(false);
	});

	it('names a sound from an iPhone so that players know it as sound', async () => {
		mic.mimeType = 'audio/mp4';
		const recording = await startRecording('audio');
		mic.speak('x');
		recording.stop();
		expect((await recording.finished)?.name).toMatch(/\.m4a$/);
	});

	it('still gives the file when the microphone is pulled out', async () => {
		const recording = await startRecording('audio');
		mic.speak('half');
		mic.unplug();
		expect((await recording.finished)?.size).toBe(4);
	});

	it('gives nothing after a cancel, and lets go of the microphone', async () => {
		const recording = await startRecording('audio');
		mic.speak('x');
		recording.cancel();
		expect(await recording.finished).toBeNull();
		expect(mic.isOn()).toBe(false);
	});

	it('can be stopped twice', async () => {
		const recording = await startRecording('audio');
		mic.speak('x');
		recording.stop();
		recording.stop();
		expect(await recording.finished).not.toBeNull();
	});
});

describe('a pause', () => {
	it('keeps what a visitor says out of the one file', async () => {
		const recording = await startRecording('audio');
		mic.speak('one');
		recording.pause();
		mic.speak('visitor');
		recording.resume();
		mic.speak('two');
		recording.stop();
		expect((await recording.finished)?.size).toBe('onetwo'.length);
	});

	it('can end in a file', async () => {
		const recording = await startRecording('audio');
		mic.speak('one');
		recording.pause();
		recording.stop();
		expect((await recording.finished)?.size).toBe(3);
		expect(mic.isOn()).toBe(false);
	});
});

describe('advice about the sound', () => {
	const looks = (peak: number, n = 20): number[] => Array<number>(n).fill(peak);

	it('says when the voice is too far away, but not in the first moment', () => {
		expect(adviceFor(looks(0.02))).toBe('quiet');
		expect(adviceFor(looks(0.02, 5))).toBeNull();
		expect(adviceFor([])).toBeNull();
	});

	it('says when it is too loud, but not for one bang', () => {
		expect(adviceFor([...looks(0.5), 1, 1, 1])).toBe('loud');
		expect(adviceFor([...looks(0.5), 1])).toBeNull();
	});

	it('forgets an old problem when the sound is good again', () => {
		expect(adviceFor([...looks(1), ...looks(0.4)])).toBeNull();
	});
});

describe('what can go wrong', () => {
	it('knows that a page without https has no microphone', () => {
		expect(canRecord()).toBe(true);
		vi.stubGlobal('navigator', {});
		expect(canRecord()).toBe(false);
	});

	it.each([
		['NotAllowedError', 'not_allowed'],
		['NotFoundError', 'no_device'],
		['Other', 'failed']
	])('%s is %s', (name, problem) => {
		expect(problemOf(Object.assign(new Error(name), { name }))).toBe(problem);
	});
});
