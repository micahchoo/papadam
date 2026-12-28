import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/svelte';
import type { Annotation, NoteChange } from '$lib/api';
import * as m from '$lib/i18n/messages';

const { propose, decide } = vi.hoisted(() => ({ propose: vi.fn(), decide: vi.fn() }));
vi.mock('$app/paths', () => ({ base: '' }));
vi.mock('$lib/api', () => ({ noteChanges: { propose, decide } }));
import CorrectNote from './CorrectNote.svelte';
import NoteChangeAnswer from './NoteChangeAnswer.svelte';

beforeEach(() => vi.clearAllMocks());

describe('a correction', () => {
	const note = {
		uuid: 'n1',
		annotation_text: '<p>Teh song</p>',
		created_by: { username: 'asha' }
	} as Annotation;

	it('starts with the words of the note, and is sent only when they changed', async () => {
		propose.mockResolvedValue({});
		render(CorrectNote, { props: { note, onclose: vi.fn() } });
		const box = screen.getByRole('textbox');
		expect(box).toHaveValue('Teh song');
		const send = screen.getByRole('button', { name: m.correct_send() });
		expect(send).toBeDisabled();
		await fireEvent.input(box, { target: { value: 'The song' } });
		await fireEvent.click(send);
		expect(propose).toHaveBeenCalledWith('n1', 'The song');
		expect(await screen.findByRole('status')).toHaveTextContent('asha');
	});

	it('keeps the words when they could not be sent', async () => {
		propose.mockRejectedValue(new Error('offline'));
		render(CorrectNote, { props: { note, onclose: vi.fn() } });
		await fireEvent.input(screen.getByRole('textbox'), { target: { value: 'The song' } });
		await fireEvent.click(screen.getByRole('button', { name: m.correct_send() }));
		expect(await screen.findByRole('alert')).toBeInTheDocument();
		expect(screen.getByRole('textbox')).toHaveValue('The song');
	});
});

describe('the author decides', () => {
	const change: NoteChange = {
		uuid: 'c1',
		who: 'ravi',
		now: '<b>Teh</b>',
		text: '<i>The</i>',
		decision: '',
		recording: 'r',
		recording_name: 'Song',
		group: 1
	};

	it.each([
		[m.correct_accept(), true],
		[m.correct_decline(), false]
	])('with one touch: %s', async (name, accept) => {
		decide.mockResolvedValue({});
		const ondone = vi.fn();
		render(NoteChangeAnswer, { props: { change, ondone } });
		// What somebody else typed is shown as typed, never used as markup
		expect(screen.getByText('<i>The</i>')).toBeInTheDocument();
		await fireEvent.click(screen.getByRole('button', { name }));
		expect(decide).toHaveBeenCalledWith('c1', accept);
		await vi.waitFor(() => expect(ondone).toHaveBeenCalled());
	});
});
