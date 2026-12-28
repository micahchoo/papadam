/**
 * Unit tests for EditMediaModal.svelte
 */

import { vi, describe, it, expect, beforeEach } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/svelte';

vi.mock('#lib/api.ts', () => ({
	archive: { update: vi.fn().mockResolvedValue({}) }
}));

import EditMediaModal from './EditMediaModal.svelte';
import { archive } from '#lib/api.ts';

describe('EditMediaModal', () => {
	beforeEach(() => {
		vi.clearAllMocks();
	});

	const defaultProps = {
		showEditModal: true,
		mediaName: 'Test Media',
		mediaDescription: 'A description',
		recordingUuid: 'uuid-123',
		groupId: 1
	};

	it('renders the heading', () => {
		render(EditMediaModal, { props: defaultProps });
		expect(screen.getByText('Edit recording')).toBeInTheDocument();
	});

	it('renders Name and Description labels', () => {
		render(EditMediaModal, { props: defaultProps });
		expect(screen.getByLabelText('Name')).toBeInTheDocument();
		expect(screen.getByLabelText(/^Description/)).toBeInTheDocument();
	});

	it('renders Save and Cancel buttons', () => {
		render(EditMediaModal, { props: defaultProps });
		expect(screen.getByText('Save')).toBeInTheDocument();
		expect(screen.getByText('Cancel')).toBeInTheDocument();
	});

	it('pre-fills form fields with provided props', () => {
		render(EditMediaModal, { props: defaultProps });
		const nameInput = screen.getByLabelText('Name') as HTMLInputElement;
		const descTextarea = screen.getByLabelText(/^Description/) as HTMLTextAreaElement;
		expect(nameInput.value).toBe('Test Media');
		expect(descTextarea.value).toBe('A description');
	});

	it('shows validation error when name is empty on submit', async () => {
		render(EditMediaModal, {
			props: { ...defaultProps, mediaName: '', mediaDescription: 'desc' }
		});
		await fireEvent.click(screen.getByText('Save'));
		expect(screen.getByText('Give a name.')).toBeInTheDocument();
	});

	it('saves a recording without a description', async () => {
		render(EditMediaModal, { props: { ...defaultProps, mediaDescription: '' } });
		await fireEvent.click(screen.getByText('Save'));
		expect(archive.update).toHaveBeenCalled();
	});

	it('shows the answers a recording has and sends the changed one', async () => {
		const question = {
			question: 'Village',
			question_type: 'text',
			question_mandatory: true
		} as const;
		render(EditMediaModal, {
			props: {
				...defaultProps,
				questions: [{ id: 7, ...question }],
				givenAnswers: [{ question_id: 7, ...question, response: 'Hampi' }]
			}
		});
		const field = screen.getByLabelText<HTMLInputElement>(/^Village/);
		expect(field.value).toBe('Hampi');
		await fireEvent.input(field, { target: { value: '' } });
		await fireEvent.click(screen.getByText('Save'));
		expect(archive.update).not.toHaveBeenCalled();
		await fireEvent.input(field, { target: { value: 'Bijapur' } });
		await fireEvent.click(screen.getByText('Save'));
		const sent = vi.mocked(archive.update).mock.calls[0]?.[1];
		expect(sent?.get('extra_group_response')).toContain('Bijapur');
	});

	it('shows API error message when update fails', async () => {
		vi.mocked(archive.update).mockRejectedValueOnce(new Error('Server Error'));
		render(EditMediaModal, { props: defaultProps });
		await fireEvent.click(screen.getByText('Save'));
		await waitFor(() => {
			expect(screen.getByText(/was not saved/)).toBeInTheDocument();
		});
	});

	it('sends the choice to hide the recording', async () => {
		render(EditMediaModal, { props: defaultProps });
		await fireEvent.click(screen.getByLabelText('Everyone can hear this'));
		await fireEvent.click(screen.getByText('Save'));
		const sent = vi.mocked(archive.update).mock.calls[0]?.[1];
		expect(sent?.get('is_public')).toBe('false');
	});

	it('does not promise that everyone can hear a recording in a private collection', () => {
		render(EditMediaModal, { props: { ...defaultProps, collectionIsPublic: false } });
		expect(screen.queryByLabelText('Everyone can hear this')).toBeNull();
		expect(screen.getByText(/collection is private/)).toBeInTheDocument();
	});

	it('sends the day to open only while the recording is closed', async () => {
		const care = {
			speaker: '',
			happened: '',
			licence: 'ask' as const,
			warning: '',
			opens_on: '2099-01-01'
		};
		(archive.update as ReturnType<typeof vi.fn>).mockResolvedValue({ data: {} });
		render(EditMediaModal, { props: { ...defaultProps, isPublic: false, care } });
		await fireEvent.click(screen.getByRole('button', { name: 'Save' }));
		const sent = (archive.update as ReturnType<typeof vi.fn>).mock.calls[0]?.[1] as FormData;
		expect([sent.get('opens_on'), sent.get('licence')]).toEqual(['2099-01-01', 'ask']);
	});

	it('forgets the day when everyone can hear it now', async () => {
		const care = {
			speaker: '',
			happened: '',
			licence: '' as const,
			warning: '',
			opens_on: '2099-01-01'
		};
		(archive.update as ReturnType<typeof vi.fn>).mockResolvedValue({ data: {} });
		render(EditMediaModal, { props: { ...defaultProps, isPublic: false, care } });
		await fireEvent.click(screen.getByRole('checkbox'));
		await fireEvent.click(screen.getByRole('button', { name: 'Save' }));
		const sent = (archive.update as ReturnType<typeof vi.fn>).mock.calls[0]?.[1] as FormData;
		expect([sent.get('opens_on'), sent.get('is_public')]).toEqual(['', 'true']);
	});
});
