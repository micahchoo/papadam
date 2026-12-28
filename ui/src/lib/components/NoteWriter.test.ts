import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/svelte';
import type { MediaStore } from '#lib/api.ts';
import * as m from '#lib/i18n/messages.js';

const { create } = vi.hoisted(() => ({ create: vi.fn() }));
vi.mock('#lib/api.ts', () => ({
	annotations: { create },
	archive: {
		similar: () => Promise.resolve({ data: [] }),
		list: () =>
			Promise.resolve({
				data: {
					results: [
						{
							uuid: 'other',
							name: 'The other song',
							group: { id: 2, name: 'Songs' },
							sound_shape: [],
							created_at: '2026-01-01T00:00:00Z'
						}
					]
				}
			})
	}
}));
vi.mock('#lib/stores.ts', async () => {
	const { readable, writable } = await import('svelte/store');
	return {
		playbackPosition: writable(42),
		selectedMediaDuration: writable(60),
		allowedAnnotationTypes: readable(['text', 'image', 'media_ref']),
		dateLocale: readable('en')
	};
});

import { WaitsInOutbox } from '#lib/outbox.ts';
import { partOf } from '#lib/note-time.ts';
import { playbackPosition } from '#lib/stores.ts';
import NoteWriter from './NoteWriter.svelte';

const calls = { onadd: vi.fn(), onstart: vi.fn(), onhear: vi.fn() };
const at = (seconds: number): void =>
	(playbackPosition as unknown as { set: (s: number) => void }).set(seconds);
function show(over: object = {}): void {
	const recording = { uuid: 'rec', file_extension: 'audio/mpeg' } as MediaStore;
	render(NoteWriter, { props: { recording, part: null, ...calls, ...over } });
}
const begin = (): Promise<unknown> => fireEvent.click(screen.getByRole('button', { name: /✎|0:/ }));
const write = (text: string): Promise<unknown> =>
	fireEvent.input(screen.getByLabelText(m.note_write()), { target: { value: text } });
const add = (): Promise<unknown> => fireEvent.click(screen.getByText(m.note_add()));
const sent = (): FormData => create.mock.calls[0]?.[0] as FormData;
const sentPart = (): [number, number] => partOf(String(sent().get('media_target'))) ?? [-1, -1];

beforeEach(() => {
	vi.clearAllMocks();
	at(42);
	create.mockResolvedValue({ data: { id: 9 } });
});

describe('NoteWriter', () => {
	it('needs only the words: the time is where the person listens', async () => {
		show();
		await begin();
		expect(calls.onstart).toHaveBeenCalled();
		await write('She means the river');
		await add();
		await waitFor(() => expect(calls.onadd).toHaveBeenCalledWith({ id: 9 }));
		const [start, end] = sentPart();
		expect(start).toBeLessThan(42);
		expect(end).toBeGreaterThan(42);
		expect(sent().get('annotation_text')).toBe('She means the river');
	});

	it('is ready for the next note after one was sent', async () => {
		show();
		await begin();
		await write('one');
		await add();
		await screen.findByText(m.note_write_at({ time: '0:42' }), { exact: false });
		at(50);
		await begin();
		expect(screen.getByLabelText(m.note_write())).toHaveValue('');
		await write('two');
		await add();
		const second = partOf(String((create.mock.calls[1]?.[0] as FormData).get('media_target')));
		expect(second?.[1]).toBeGreaterThan(50);
	});

	it('takes the part that was drawn, and lets it go again', async () => {
		show({ part: [10, 20] });
		await begin();
		await write('this');
		await add();
		expect(sentPart()).toEqual([10, 20]);
	});

	it('moves an end by touch, by typing, and by listening', async () => {
		show({ part: [10, 20] });
		await begin();
		await fireEvent.click(screen.getByLabelText(m.note_part_earlier({ end: m.note_edit_start() })));
		await fireEvent.click(screen.getByText(m.note_part_until({ time: '0:42' })));
		await write('x');
		await add();
		expect(sentPart()).toEqual([9, 42]);
	});

	it('does not believe a time that is not one, or that is outside the recording', async () => {
		show({ part: [10, 20] });
		await begin();
		const end = screen.getByRole('textbox', { name: m.note_edit_end() });
		await fireEvent.change(end, { target: { value: 'soon' } });
		expect(end).toHaveValue('0:20');
		await fireEvent.change(end, { target: { value: '99:00' } });
		expect(end).toHaveValue('1:00');
	});

	it('asks for words, a file or a recording before it sends', async () => {
		show();
		await begin();
		await add();
		expect(screen.getByRole('alert')).toBeInTheDocument();
		await fireEvent.change(screen.getByLabelText(m.note_edit_kind()), {
			target: { value: 'image' }
		});
		await add();
		expect(screen.getByRole('alert')).toHaveTextContent(m.note_edit_file_needed());
		expect(create).not.toHaveBeenCalled();
	});

	it('links another recording by its name', async () => {
		show();
		await begin();
		await fireEvent.change(screen.getByLabelText(m.note_edit_kind()), {
			target: { value: 'media_ref' }
		});
		await fireEvent.input(screen.getByLabelText(m.note_link_choose()), {
			target: { value: 'song' }
		});
		await fireEvent.click(screen.getByText(m.search_go()));
		await fireEvent.click(await screen.findByText('The other song'));
		await add();
		expect(sent().get('media_ref_uuid')).toBe('other');
	});

	it('gives a picture no time', async () => {
		show({ recording: { uuid: 'p', file_extension: 'image/png' } });
		await fireEvent.click(screen.getByText(m.note_new()));
		await write('the well');
		await add();
		expect(sent().has('media_target')).toBe(false);
	});

	it('keeps the words when sending fails, and lets them go to the outbox', async () => {
		create.mockRejectedValueOnce(new Error('500')).mockRejectedValueOnce(new WaitsInOutbox());
		show();
		await begin();
		await write('keep me');
		await add();
		expect(await screen.findByRole('alert')).toHaveTextContent(m.note_failed());
		expect(screen.getByLabelText(m.note_write())).toHaveValue('keep me');
		await add();
		await waitFor(() => expect(screen.queryByLabelText(m.note_write())).not.toBeInTheDocument());
	});
});
