import { beforeEach, expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/svelte';

const api = vi.hoisted(() => ({
	exhibit: vi.fn(),
	create: vi.fn(),
	list: vi.fn(),
	notes: vi.fn(),
	recording: vi.fn(),
	note: vi.fn()
}));
vi.mock('#lib/api.ts', () => ({
	exhibits: { get: api.exhibit, blocks: { create: api.create } },
	archive: { list: api.list, get: api.recording },
	annotations: { byMedia: api.notes, get: api.note }
}));
vi.mock('#lib/stores.ts', async () => {
	const { readable } = await import('svelte/store');
	return { exhibitEnabled: readable(true), isAuthenticated: readable(true) };
});

import { page } from '$app/state';
import * as m from '#lib/i18n/messages.js';
import Edit from './+page.svelte';

const NOTE = { uuid: 'n1', annotation_text: '<p>Her voice</p>', annotation_type: 'text' };

beforeEach(() => {
	vi.resetAllMocks();
	Object.assign(page, { params: { uuid: 'x' } });
	api.exhibit.mockResolvedValue({ data: { title: 'Monsoon', group: 7, story: '', blocks: [] } });
	api.list.mockResolvedValue({
		data: { results: [{ uuid: 'r1', name: 'Song of rain' }], next: null }
	});
	api.notes.mockResolvedValue({ data: [NOTE] });
	// The answer has only the numbers of the part, not what it shows
	api.create.mockImplementation((_exhibit: string, sent: { order: number }) =>
		Promise.resolve({ data: { ...sent, id: sent.order + 1, story: '' } })
	);
});

it('shows a new part at once, without asking for what the list has already', async () => {
	render(Edit);
	await fireEvent.click(await screen.findByLabelText(`${m.exedit_put()}: Song of rain`));
	expect(await screen.findByText('1. Song of rain')).toBeTruthy();

	const notes = screen.getByText(m.exedit_notes()).closest('details') as HTMLDetailsElement;
	notes.open = true;
	await fireEvent(notes, new Event('toggle'));
	const row = (await screen.findByText('Her voice')).parentElement as HTMLElement;
	await fireEvent.click(row.querySelector('button') as HTMLButtonElement);
	expect(await screen.findByText('2. Her voice')).toBeTruthy();

	const sent = (nr: number): unknown => api.create.mock.calls[nr]?.[1];
	expect(sent(0)).toMatchObject({
		block_type: 'media',
		media_uuid: 'r1',
		annotation_uuid: null,
		order: 0
	});
	expect(sent(1)).toMatchObject({
		block_type: 'annotation',
		media_uuid: null,
		annotation_uuid: 'n1',
		order: 1
	});
	expect(api.recording).not.toHaveBeenCalled();
	expect(api.note).not.toHaveBeenCalled();
});
