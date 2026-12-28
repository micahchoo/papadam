import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/svelte';
import { get } from 'svelte/store';

const api = vi.hoisted(() => ({
	get: vi.fn(),
	change: vi.fn(),
	remove: vi.fn(),
	create: vi.fn(),
	makeProgramme: vi.fn()
}));
vi.mock('#lib/api.ts', () => ({
	playLists: api,
	isAxiosError: (e: { response?: unknown }) => Boolean(e.response)
}));
vi.mock('$app/navigation', () => ({ goto: vi.fn() }));
const job = vi.hoisted(() => ({ jobDone: vi.fn() }));
vi.mock('#lib/events.ts', () => job);

import { page } from '$app/state';
import * as m from '#lib/i18n/messages.js';
import { queue } from '#lib/queue.ts';
import { undoOffer } from '#lib/undo.ts';
import Page from './+page.svelte';

const song = (uuid: string, more = {}) => ({
	uuid,
	name: `Song ${uuid}`,
	group: { id: 5, name: 'Voices' },
	created_at: '2026-01-01T00:00:00Z',
	upload: 'x.mp3',
	file_extension: 'audio/mpeg',
	warning: '',
	licence: '',
	tags: [],
	...more
});
const list = (more = {}) => ({
	uuid: 'l1',
	name: 'Rain',
	mine: true,
	by: 'Asha',
	is_shared: false,
	greeting: '',
	programme: '',
	recordings: [song('a'), song('b'), song('c', { warning: 'A death', licence: 'ask' })],
	...more
});

beforeEach(() => {
	vi.resetAllMocks();
	Object.assign(page, { params: { uuid: 'l1' } });
	api.get.mockResolvedValue({ data: list() });
	api.change.mockResolvedValue({ data: list() });
});

describe('a list of recordings', () => {
	it('plays in the order of the list, and lets a hard story wait for a choice', async () => {
		render(Page);
		await fireEvent.click(await screen.findByRole('button', { name: /Play all/ }));
		expect(get(queue)?.tracks.map((t) => t.uuid)).toEqual(['a', 'b']);
	});

	it('moves one recording by one place', async () => {
		render(Page);
		await fireEvent.click(await screen.findByLabelText(m.exedit_down({ name: 'Song a' })));
		expect(api.change).toHaveBeenCalledWith('l1', { recordings: ['b', 'a', 'c'] });
	});

	it('gives a visitor nothing to change', async () => {
		api.get.mockResolvedValue({ data: list({ mine: false }) });
		render(Page);
		expect(await screen.findByText(m.lists_by({ name: 'Asha' }))).toBeTruthy();
		expect(screen.queryByLabelText(m.lists_out({ name: 'Song a' }))).toBeNull();
		expect(screen.queryByText(m.radio_title())).toBeNull();
	});

	it('brings a deleted list back with the same recordings', async () => {
		api.create.mockResolvedValue({ data: { uuid: 'l2' } });
		render(Page);
		await fireEvent.click(await screen.findByRole('button', { name: m.lists_delete() }));
		await vi.waitFor(() => expect(get(undoOffer)?.text).toBe(m.lists_deleted()));
		await get(undoOffer)?.undo();
		expect(api.create).toHaveBeenCalledWith('Rain', ['a', 'b', 'c']);
	});

	it('names what the community must be asked about before it goes on the radio', async () => {
		render(Page);
		expect(await screen.findByText(m.radio_ask({ names: '“Song c”' }))).toBeTruthy();
	});

	it('says so when the file was not made', async () => {
		api.makeProgramme.mockResolvedValue({ data: { job_id: 'j' } });
		job.jobDone.mockResolvedValue(false);
		render(Page);
		await fireEvent.click(await screen.findByRole('button', { name: m.radio_make() }));
		expect((await screen.findByRole('alert')).textContent).toBe(m.sound_failed());
	});

	it('tells who opens a closed link what to do', async () => {
		api.get.mockRejectedValue({ response: { status: 404 } });
		render(Page);
		expect((await screen.findByRole('alert')).textContent).toBe(m.lists_unknown());
	});
});
