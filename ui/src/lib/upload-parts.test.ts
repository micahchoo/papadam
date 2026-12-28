import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { AxiosError } from 'axios';
import type { AxiosResponse } from 'axios';

const uploads = vi.hoisted(() => ({ start: vi.fn(), get: vi.fn(), sendPart: vi.fn() }));
vi.mock('#lib/api.ts', async () => ({
	uploads,
	isAxiosError: (await import('axios')).isAxiosError
}));

import { forgetUpload, sendInParts } from './upload-parts';

const file = new File(['abcdefghij'], 'song.mp3', { type: 'audio/mpeg', lastModified: 5 });
const offline = () => new AxiosError('Network Error', 'ERR_NETWORK');
const refusal = (status: number) =>
	new AxiosError(String(status), undefined, undefined, undefined, { status } as AxiosResponse);
const sent = () => uploads.sendPart.mock.calls.map((call) => call[1] as number);

let stop: AbortController;
const send = (onprogress = vi.fn()) => sendInParts(file, stop.signal, onprogress);

beforeEach(() => {
	vi.useFakeTimers();
	vi.resetAllMocks();
	localStorage.clear();
	stop = new AbortController();
	uploads.start.mockResolvedValue({ data: { id: 'u1', part_size: 4, received: [] } });
	uploads.sendPart.mockResolvedValue({});
});
afterEach(() => vi.useRealTimers());

describe('sendInParts', () => {
	it('sends the whole file and nothing twice', async () => {
		await expect(send()).resolves.toBe('u1');
		expect(sent()).toEqual([0, 1, 2]);
		const sizes = uploads.sendPart.mock.calls.map((call) => (call[2] as Blob).size);
		expect(sizes.reduce((a, b) => a + b)).toBe(file.size);
	});

	it('waits when the network goes away, tells it, and sends only that part again', async () => {
		uploads.sendPart
			.mockResolvedValueOnce({})
			.mockRejectedValueOnce(offline())
			.mockRejectedValueOnce(refusal(503));
		const waited: boolean[] = [];
		const done = send(vi.fn((p: { waiting: boolean }) => waited.push(p.waiting)));
		await vi.runAllTimersAsync();
		await done;
		expect(sent()).toEqual([0, 1, 1, 1, 2]);
		expect(waited).toContain(true);
		expect(waited.at(-1)).toBe(false);
	});

	it('goes on at once when the network is back', async () => {
		uploads.sendPart.mockRejectedValueOnce(offline());
		const done = send();
		await vi.advanceTimersByTimeAsync(10);
		expect(sent()).toEqual([0]);
		window.dispatchEvent(new Event('online'));
		await vi.advanceTimersByTimeAsync(10);
		await done;
		expect(sent()).toEqual([0, 0, 1, 2]);
	});

	it('goes on with the same file after the page was closed', async () => {
		await send();
		uploads.sendPart.mockClear();
		uploads.get.mockResolvedValue({ data: { id: 'u1', part_size: 4, received: [0, 2] } });
		await send();
		expect(sent()).toEqual([1]);
		expect(uploads.start).toHaveBeenCalledTimes(1);
	});

	it('starts anew when the server has forgotten it, or it is finished', async () => {
		await send();
		uploads.get.mockRejectedValue(refusal(404));
		await send();
		forgetUpload(file);
		await send();
		expect(uploads.start).toHaveBeenCalledTimes(3);
	});

	it('does not try for ever when the server says no', async () => {
		uploads.sendPart.mockRejectedValue(refusal(400));
		await expect(send()).rejects.toThrow('400');
		expect(sent()).toEqual([0]);
	});

	it('stops when the person stops it, also while it waits', async () => {
		uploads.sendPart.mockRejectedValue(offline());
		const done = expect(send()).rejects.toThrow();
		await vi.advanceTimersByTimeAsync(10);
		stop.abort();
		await vi.advanceTimersByTimeAsync(60_000);
		await done;
		expect(sent()).toEqual([0]);
	});
});
