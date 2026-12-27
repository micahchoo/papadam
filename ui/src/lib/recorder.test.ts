import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { canRecord, problemOf, startRecording } from './recorder';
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
