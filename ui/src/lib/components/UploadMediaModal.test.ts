/**
 * Unit tests for UploadMediaModal.svelte
 */

import { vi, describe, it, expect, beforeEach } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/svelte';
import type { Group } from '$lib/api';

vi.mock('$lib/api', () => ({
	archive: {
		create: vi.fn().mockResolvedValue({ data: { uuid: 'new-uuid', job_id: null } })
	}
}));

vi.mock('$lib/events', () => ({
	pollJob: vi.fn(() => ({ stop: vi.fn() }))
}));

vi.mock('$lib/stores', async () => {
	const { writable } = await import('svelte/store');
	return {
		selectedGroupDetails: writable(null),
		groupMediaList: writable([])
	};
});

import UploadMediaModal from './UploadMediaModal.svelte';
import { archive } from '$lib/api';
import { selectedGroupDetails } from '$lib/stores';

 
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

	it('says so when sending fails and keeps the name', async () => {
		vi.mocked(archive.create).mockRejectedValueOnce(new Error('offline'));
		render(UploadMediaModal, { props: { showUploadModal: true } });
		await fill('Song');
		await fireEvent.click(screen.getByText('Add'));
		expect(await screen.findByRole('alert')).toBeInTheDocument();
		expect(screen.getByLabelText<HTMLInputElement>('Name').value).toBe('Song');
	});
});
