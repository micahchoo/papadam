import { beforeEach, describe, expect, it, vi } from 'vitest';

const { create, sendInParts, waits } = vi.hoisted(() => ({
	create: vi.fn(),
	sendInParts: vi.fn(),
	waits: vi.fn()
}));
vi.mock('#lib/api.ts', () => ({ archive: { create } }));
vi.mock('#lib/shared-phone.ts', () => ({ whileWorking: <T>(work: Promise<T>) => work }));
vi.mock('#lib/outbox.ts', () => ({ waitsForWifi: waits, connection: () => undefined }));
vi.mock('#lib/upload-parts.ts', async (original) => ({
	...(await original<object>()),
	sendInParts,
	forgetUpload: vi.fn()
}));

import { sendRecording } from './send-recording';
import { WORTH_PARTS } from './upload-parts';

const file = (size: number): File =>
	Object.defineProperty(new File(['x'], 'a.mp3'), 'size', { value: size });

beforeEach(() => {
	vi.resetAllMocks();
	create.mockResolvedValue({ data: { uuid: 'made' } });
	sendInParts.mockResolvedValue('upload-1');
});

describe('sendRecording on mobile data, when the person wants Wi-Fi', () => {
	it('gives a file of some minutes to the outbox and sends no part', async () => {
		waits.mockResolvedValue(true);
		const form = new FormData();
		await sendRecording(file(WORTH_PARTS * 5), form, new AbortController().signal, vi.fn());
		expect(sendInParts).not.toHaveBeenCalled();
		expect(form.has('upload')).toBe(true);
	});

	it('holds a very long film in the window, says why, and lets the person stop', async () => {
		waits.mockResolvedValue(true);
		const stop = new AbortController();
		const said = vi.fn();
		const sent = sendRecording(file(WORTH_PARTS * 200), new FormData(), stop.signal, said);
		await vi.waitFor(() =>
			expect(said).toHaveBeenCalledWith(expect.objectContaining({ wifi: true }))
		);
		stop.abort();
		await expect(sent).rejects.toThrow();
		expect(sendInParts).not.toHaveBeenCalled();
	});

	it('sends in parts as before on Wi-Fi', async () => {
		waits.mockResolvedValue(false);
		await sendRecording(
			file(WORTH_PARTS * 5),
			new FormData(),
			new AbortController().signal,
			vi.fn()
		);
		expect(sendInParts).toHaveBeenCalledOnce();
	});
});
