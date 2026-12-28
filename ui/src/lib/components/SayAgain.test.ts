import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/svelte';

const api = vi.hoisted(() => ({
	annotations: { create: vi.fn() },
	archive: { setTurns: vi.fn() },
	languages: vi.fn().mockResolvedValue({ data: [] })
}));
vi.mock('#lib/api.ts', () => api);

import type { Annotation, MediaStore } from '#lib/api.ts';
import * as m from '#lib/i18n/messages.js';
import { playbackPosition } from '#lib/stores.ts';
import NoteWriter from './NoteWriter.svelte';
import SayAgain from './SayAgain.svelte';
import WhoSpeaks from './WhoSpeaks.svelte';

const recording = {
	uuid: 'r1',
	name: 'Circle',
	file_extension: 'audio/mpeg',
	group: { id: 5, name: 'Voices' },
	turns: [
		{ start: 0, name: 'Asha', picture: '👵' },
		{ start: 9, name: 'Ravi', picture: '👨' }
	]
} as unknown as MediaStore;
const said = (more: object) => ({ said_again: 'slow', said_in: '', ...more }) as Annotation;
const calls = { onadd: vi.fn(), onlisten: vi.fn(), onstop: vi.fn(), onhear: vi.fn() };

beforeEach(() => {
	vi.clearAllMocks();
	playbackPosition.set(0);
});

describe('saying it again', () => {
	it('goes on behind the last sentence that somebody said', async () => {
		const notes = [
			said({ media_target: 't=0,4' }),
			said({ media_target: 't=4,8.5' }),
			said({ media_target: 't=0,60', said_again: 'translation', said_in: 'Hindi' })
		];
		render(SayAgain, { recording, notes, ...calls });
		await fireEvent.click(screen.getByRole('button', { name: /Listen from/ }));
		expect(calls.onlisten).toHaveBeenCalledWith(8.5);
	});

	it('offers to hear the sentence once more, or to leave it out', async () => {
		render(SayAgain, { recording, notes: [], ...calls });
		await fireEvent.click(screen.getByRole('button', { name: /Listen from/ }));
		playbackPosition.set(5);
		await fireEvent.click(screen.getByRole('button', { name: /That was one sentence/ }));
		await fireEvent.click(screen.getByRole('button', { name: /Hear it once more/ }));
		expect(calls.onhear).toHaveBeenCalledWith([0, 5]);
		await fireEvent.click(screen.getByRole('button', { name: m.again_skip() }));
		await fireEvent.click(screen.getByRole('button', { name: /Listen from/ }));
		expect(calls.onlisten).toHaveBeenLastCalledWith(5);
	});

	it('asks for the language before a translation', async () => {
		render(SayAgain, { recording, notes: [], ...calls });
		await fireEvent.click(screen.getByLabelText(m.again_other()));
		expect(screen.queryByRole('button', { name: /Listen from/ })).not.toBeInTheDocument();
		await fireEvent.input(screen.getByLabelText(m.again_language()), {
			target: { value: 'Hindi' }
		});
		expect(screen.getByRole('button', { name: /Listen from/ })).toBeInTheDocument();
	});
});

describe('who speaks', () => {
	it('writes a turn at the second of the touch, and takes it back', async () => {
		api.archive.setTurns.mockResolvedValue({ data: recording });
		render(WhoSpeaks, { recording, onchange: vi.fn() });
		playbackPosition.set(4.04);
		await fireEvent.click(screen.getByRole('button', { name: /Ravi/ }));
		await vi.waitFor(() => expect(api.archive.setTurns).toHaveBeenCalledTimes(1));
		const stored = api.archive.setTurns.mock.calls[0]?.[1] as { start: number; name: string }[];
		expect(stored.map((t) => [t.start, t.name])).toEqual([
			[0, 'Asha'],
			[4, 'Ravi'],
			[9, 'Ravi']
		]);
		await fireEvent.click(screen.getByRole('button', { name: /Take back/ }));
		await vi.waitFor(() =>
			expect(api.archive.setTurns).toHaveBeenLastCalledWith('r1', recording.turns)
		);
	});

	it('keeps the touches and says so when they are not saved', async () => {
		api.archive.setTurns.mockRejectedValue(new Error('offline'));
		render(WhoSpeaks, { recording, onchange: vi.fn() });
		await fireEvent.click(screen.getByRole('button', { name: /Asha/ }));
		expect(await screen.findByRole('alert')).toHaveTextContent(m.set_not_saved());
	});
});

describe('what was said here?', () => {
	const props = { recording, part: null, onadd: vi.fn(), onstart: vi.fn(), onhear: vi.fn() };

	it('asks about the last ten seconds with one touch, and the sound plays on', async () => {
		api.annotations.create.mockResolvedValue({ data: {} });
		render(NoteWriter, props);
		playbackPosition.set(42);
		await fireEvent.click(screen.getByRole('button', { name: /What was said here/ }));
		expect(await screen.findByRole('status')).toHaveTextContent(m.asked_sent());
		const form = api.annotations.create.mock.calls[0]?.[0] as FormData;
		expect(form.get('media_target')).toBe('t=32.0,42.0');
		expect(form.get('is_question')).toBe('true');
		expect(props.onstart).not.toHaveBeenCalled();
	});

	it('does not say that it waits when it was not sent', async () => {
		api.annotations.create.mockRejectedValue(new Error('500'));
		render(NoteWriter, props);
		await fireEvent.click(screen.getByRole('button', { name: /What was said here/ }));
		expect(await screen.findByRole('alert')).toBeInTheDocument();
		expect(screen.queryByRole('status')).not.toBeInTheDocument();
	});
});
