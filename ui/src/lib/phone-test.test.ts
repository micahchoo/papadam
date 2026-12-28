import { afterEach, describe, expect, it, vi } from 'vitest';

const recorder = vi.hoisted(() => ({ canRecord: vi.fn(() => true), startRecording: vi.fn() }));
vi.mock('#lib/recorder.ts', () => recorder);

import { testMicrophone, testNetwork, testSpace } from './phone-test';

const file = new File(['x'], 'a.webm');
function hears(peak: number | null): void {
	let done: (f: File) => void = () => undefined;
	const finished = new Promise<File>((resolve) => (done = resolve));
	recorder.startRecording.mockResolvedValue({ peak: () => peak, stop: () => done(file), finished });
}
afterEach(() => vi.unstubAllGlobals());

describe('the microphone', () => {
	it.each([
		[0.4, 'good'],
		[0.01, 'quiet'],
		[null, 'good'] // this browser cannot measure, so the person listens
	])('at a loudness of %s it is %s', async (peak, is) => {
		hears(peak);
		expect(await testMicrophone(250)).toEqual({ is, file });
	});

	it('cannot be used when the person or the phone says no', async () => {
		recorder.startRecording.mockRejectedValue(new DOMException('', 'NotAllowedError'));
		expect(await testMicrophone(1)).toEqual({ is: 'cannot' });
	});
});

describe('the space', () => {
	const free = (estimate: unknown) => vi.stubGlobal('navigator', { storage: { estimate } });
	it('is measured less what is used', async () => {
		free(() => Promise.resolve({ quota: 500e6, usage: 450e6 }));
		expect(await testSpace()).toEqual({ is: 'bad', mb: 50 });
	});
	it('is unknown in a browser that does not tell', async () => {
		vi.stubGlobal('navigator', {});
		expect(await testSpace()).toEqual({ is: 'unknown' });
	});
});

describe('the network', () => {
	const answers = (bytes: number, ms: number) => {
		let now = 0;
		vi.spyOn(performance, 'now').mockImplementation(() => now);
		vi.stubGlobal('fetch', () => {
			now += ms;
			return Promise.resolve(new Response(new Uint8Array(bytes)));
		});
	};
	it.each([
		[200, 'good'],
		[4_000, 'slow'],
		[30_000, 'bad']
	])('that needs %i ms for a picture is %s', async (ms, is) => {
		answers(150_000, ms);
		expect(await testNetwork()).toBe(is);
	});
	it('is away when nothing answers', async () => {
		vi.stubGlobal('fetch', () => Promise.reject(new TypeError('no network')));
		expect(await testNetwork()).toBe('none');
	});
});
