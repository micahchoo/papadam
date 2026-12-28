import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/svelte';
import { fakeMicrophone } from '../../../tests/mocks/microphone';

const { create } = vi.hoisted(() => ({ create: vi.fn() }));
vi.mock('#lib/api.ts', () => ({ annotations: { create } }));
vi.mock('#lib/stores.ts', async () => {
	const { readable } = await import('svelte/store');
	return { playbackPosition: readable(55), selectedMediaDuration: readable(60) };
});

import HoldToAnswer from './HoldToAnswer.svelte';

let mic: ReturnType<typeof fakeMicrophone>;
const calls = { onanswer: vi.fn(), onstart: vi.fn(), onend: vi.fn() };
let now = 1_000;

beforeEach(() => {
	vi.clearAllMocks();
	mic = fakeMicrophone();
	vi.spyOn(Date, 'now').mockImplementation(() => now);
	create.mockResolvedValue({ data: { id: 9 } });
	render(HoldToAnswer, { recordingUuid: 'rec-1', ...calls });
});
afterEach(() => {
	vi.unstubAllGlobals();
	vi.restoreAllMocks();
});

const press = async () => {
	await fireEvent.pointerDown(screen.getByRole('button', { name: /Hold to answer/ }), {
		button: 0
	});
	await waitFor(() => expect(mic.isOn()).toBe(true));
	await screen.findByText('Discard');
};
const release = (after: number) => {
	now += after;
	return fireEvent.pointerUp(screen.getByRole('button', { name: /Let go|answer|send/i }));
};
const sent = () => create.mock.calls[0]?.[0] as FormData;

describe('HoldToAnswer', () => {
	it('puts the answer on the moment of the press, inside the recording', async () => {
		await press();
		expect(calls.onstart).toHaveBeenCalled();
		mic.speak('hello');
		await release(3_000);
		await waitFor(() => expect(calls.onanswer).toHaveBeenCalledWith({ id: 9 }));
		expect(sent().get('media_reference_id')).toBe('rec-1');
		expect(sent().get('media_target')).toBe('t=55.0,60.0');
		expect((sent().get('annotation_audio') as File).size).toBe(5);
		expect(calls.onend).toHaveBeenCalled();
	});

	it('a short tap keeps recording until the next tap', async () => {
		await press();
		mic.speak('hello');
		await release(100);
		expect(create).not.toHaveBeenCalled();
		await fireEvent.pointerDown(screen.getByRole('button', { name: /Tap to send/ }), { button: 0 });
		await waitFor(() => expect(create).toHaveBeenCalledTimes(1));
	});

	it('sends nothing after a discard', async () => {
		await press();
		mic.speak('oops');
		await release(100);
		await fireEvent.click(screen.getByText('Discard'));
		await waitFor(() => expect(mic.isOn()).toBe(false));
		expect(create).not.toHaveBeenCalled();
	});

	it('keeps what the person said when sending fails', async () => {
		create.mockRejectedValueOnce(new Error('offline'));
		await press();
		mic.speak('hello');
		await release(3_000);
		await fireEvent.click(await screen.findByText('Try again'));
		await waitFor(() => expect(calls.onanswer).toHaveBeenCalledTimes(1));
		expect(create.mock.calls[1]?.[0]).toBe(sent());
	});

	it('explains a refused microphone and lets the player go on', async () => {
		mic.refuse = Object.assign(new Error('no'), { name: 'NotAllowedError' });
		await fireEvent.pointerDown(screen.getByRole('button'), { button: 0 });
		expect(await screen.findByRole('alert')).toHaveTextContent(/microphone/i);
		expect(calls.onend).toHaveBeenCalled();
	});
});
