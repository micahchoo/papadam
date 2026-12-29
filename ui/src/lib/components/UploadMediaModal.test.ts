/**
 * Unit tests for UploadMediaModal.svelte
 */

import { vi, describe, it, expect, beforeEach } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/svelte';
import type { Group } from '#lib/api.ts';

vi.mock('#lib/api.ts', () => ({
	archive: {
		create: vi.fn().mockResolvedValue({ data: { uuid: 'new-uuid', job_id: null } })
	}
}));

vi.mock('#lib/events.ts', () => ({
	pollJob: vi.fn(() => ({ stop: vi.fn() }))
}));

vi.mock('#lib/stores.ts', async () => {
	const { writable } = await import('svelte/store');
	return {
		selectedGroupDetails: writable(null),
		groupMediaList: writable([])
	};
});

vi.mock('#lib/keep.ts', () => ({ allRecordings: vi.fn().mockResolvedValue([]) }));

import * as m from '#lib/i18n/messages.js';
import UploadMediaModal from './UploadMediaModal.svelte';
import { archive } from '#lib/api.ts';
import { pollJob } from '#lib/events.ts';
import { selectedGroupDetails } from '#lib/stores.ts';

const set = (store: unknown, value: unknown) => (store as any).set(value);

const MOCK_GROUP: Group = {
	id: 1,
	name: 'Test Group',
	description: '',
	is_public: true,
	is_active: true,
	users: [],
	extra_group_questions: [],
	delete_wait_for: 0,
	delete_at: null,
	created_at: '2024-01-01T00:00:00Z',
	updated_at: '2024-01-01T00:00:00Z'
};

describe('UploadMediaModal', () => {
	beforeEach(() => {
		vi.clearAllMocks();
		// jsdom has no object URLs
		URL.createObjectURL = vi.fn(() => 'blob:song');
		URL.revokeObjectURL = vi.fn();
		set(selectedGroupDetails, MOCK_GROUP);
	});

	const file = new File(['x'], 'song.mp3', { type: 'audio/mpeg' });
	const fill = async (name: string, chosen = true) => {
		await fireEvent.input(screen.getByLabelText('Name'), { target: { value: name } });
		if (chosen) {
			await fireEvent.change(screen.getByLabelText('Recording'), { target: { files: [file] } });
		}
	};
	const ask = (type: 'text' | 'number', required: boolean) =>
		set(selectedGroupDetails, {
			...MOCK_GROUP,
			extra_group_questions: [
				{ id: 7, question: 'Year', question_type: type, question_mandatory: required }
			]
		});

	it('names the collection', () => {
		render(UploadMediaModal, { props: { showUploadModal: true } });
		expect(screen.getByText(/Add to Test Group/)).toBeInTheDocument();
	});

	it('says what is missing and sends nothing', async () => {
		render(UploadMediaModal, { props: { showUploadModal: true } });
		await fill('Song', false);
		await fireEvent.click(screen.getByText('Add'));
		expect(screen.getByRole('alert')).toBeInTheDocument();
		expect(archive.create).not.toHaveBeenCalled();
	});

	it('sends a recording without a description', async () => {
		render(UploadMediaModal, { props: { showUploadModal: true } });
		await fill('Song');
		await fireEvent.click(screen.getByText('Add'));
		const sent = vi.mocked(archive.create).mock.calls[0]?.[0];
		expect(sent?.get('name')).toBe('Song');
		expect(sent?.has('extra_group_response')).toBe(false);
	});

	it('asks for the required answer before it sends', async () => {
		ask('number', true);
		render(UploadMediaModal, { props: { showUploadModal: true } });
		await fill('Song');
		await fireEvent.click(screen.getByText('Add'));
		expect(screen.getByText('Please answer this question.')).toBeInTheDocument();
		await fireEvent.input(screen.getByLabelText(/^Year/), { target: { value: 'long ago' } });
		await fireEvent.click(screen.getByText('Add'));
		expect(screen.getByText(/give a number/)).toBeInTheDocument();
		expect(archive.create).not.toHaveBeenCalled();
		await fireEvent.input(screen.getByLabelText(/^Year/), { target: { value: '1990' } });
		await fireEvent.click(screen.getByText('Add'));
		const sent = vi.mocked(archive.create).mock.calls[0]?.[0];
		expect(sent?.get('extra_group_response')).toContain('"response":"1990"');
	});

	it('takes many files, names each after its file, and gives all the same tags', async () => {
		render(UploadMediaModal, { props: { showUploadModal: true } });
		const files = [
			file,
			new File(['yy'], 'Old_rain.wma'),
			new File(['z'], 'list.txt', { type: 'text/plain' }),
			new File(['z'], '._song.mp3')
		];
		await fireEvent.change(screen.getByLabelText('Recording'), { target: { files } });
		expect(screen.queryByLabelText('Name')).toBeNull();
		expect(screen.getByText(m.many_left_out({ count: '2' }))).toBeInTheDocument();
		await fireEvent.input(screen.getByLabelText(/^Tags/), { target: { value: 'old' } });
		await fireEvent.click(screen.getByText('Add'));
		await screen.findByText(m.many_progress({ done: '2', count: '2' }));
		const sent = vi
			.mocked(archive.create)
			.mock.calls.map(([form]) => [form.get('name'), form.get('tags'), form.get('group')]);
		expect(sent).toEqual([
			['Old rain', 'old', '1'],
			['song', 'old', '1']
		]);
	});

	it('goes back to one file when only one is a recording', async () => {
		render(UploadMediaModal, { props: { showUploadModal: true } });
		await fireEvent.change(screen.getByLabelText('Recording'), {
			target: { files: [new File(['z'], 'list.txt', { type: 'text/plain' }), file] }
		});
		expect(screen.getByLabelText('Name')).toBeInTheDocument();
	});

	it('says that a folder without recordings has none', async () => {
		render(UploadMediaModal, { props: { showUploadModal: true } });
		const text = new File(['z'], 'a.txt', { type: 'text/plain' });
		await fireEvent.change(screen.getByLabelText('Recording'), { target: { files: [text, text] } });
		expect(screen.getByRole('alert')).toHaveTextContent(m.many_none());
	});

	it('can be closed while the recording waits to be prepared', async () => {
		vi.mocked(archive.create).mockResolvedValueOnce({
			data: { uuid: 'new-uuid', job_id: 'a-job' }
		} as never);
		const stop = vi.fn();
		vi.mocked(pollJob).mockReturnValueOnce({ stop } as never);
		render(UploadMediaModal, { props: { showUploadModal: true } });
		await fill('A film');
		await fireEvent.click(screen.getByRole('button', { name: m.upload_send() }));
		expect(await screen.findByText(m.upload_arrived())).toBeVisible();
		await fireEvent.click(screen.getByRole('button', { name: m.many_close() }));
		expect(stop).toHaveBeenCalled();
	});

	it('says so when sending fails and keeps the name', async () => {
		vi.mocked(archive.create).mockRejectedValueOnce(new Error('offline'));
		render(UploadMediaModal, { props: { showUploadModal: true } });
		await fill('Song');
		await fireEvent.click(screen.getByText('Add'));
		expect(await screen.findByRole('alert')).toBeInTheDocument();
		expect(screen.getByLabelText<HTMLInputElement>('Name').value).toBe('Song');
	});
});
