import { afterEach, expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/svelte';
import * as m from '#lib/i18n/messages.js';
import Recorder from './Recorder.svelte';

// Here, as on a page without https, the browser gives no microphone
const touch = (coarse: boolean) => vi.stubGlobal('matchMedia', () => ({ matches: coarse }));
afterEach(() => vi.unstubAllGlobals());

it('opens the recorder of the phone when the browser gives no microphone', async () => {
	touch(true);
	const onrecorded = vi.fn();
	render(Recorder, { onrecorded });
	const button = screen.getByLabelText(m.record_audio());
	expect(button).toHaveAttribute('capture');
	await fireEvent.change(button, { target: { files: [] } });
	expect(onrecorded, 'the person came back without a recording').not.toHaveBeenCalled();
	const file = new File(['x'], 'voice.m4a', { type: 'audio/mp4' });
	await fireEvent.change(button, { target: { files: [file] } });
	expect(onrecorded).toHaveBeenCalledWith(file);
});

it('offers no recorder on a computer that has none', () => {
	touch(false);
	render(Recorder, { onrecorded: vi.fn() });
	expect(screen.queryByLabelText(m.record_audio())).toBeNull();
});
