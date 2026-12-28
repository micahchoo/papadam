import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/svelte';

const { importexport } = vi.hoisted(() => ({
	importexport: {
		listRequests: vi.fn(),
		requestImport: vi.fn(),
		requestExport: vi.fn(),
		remove: vi.fn()
	}
}));
vi.mock('#lib/api.ts', () => ({ importexport, uploads: {} }));
vi.mock('#lib/stores.ts', async () => {
	const { readable } = await import('svelte/store');
	return {
		currentUser: readable({
			groups: [
				{ id: 2, name: 'Songs' },
				{ id: 3, name: 'Only listening' }
			]
		}),
		canAdd: readable((id: number) => id === 2),
		dateLocale: readable('en')
	};
});

import * as m from '#lib/i18n/messages.js';
import FilesPanel from './FilesPanel.svelte';

const request = (over: object) => ({
	request_id: 'r1',
	requested_at: '2026-01-01T00:00:00Z',
	request_type: 'export',
	is_complete: true,
	is_authorized: true,
	ie_metadata: {},
	requested_file: '/files/a.tar',
	...over
});
const listed = (...items: object[]) =>
	importexport.listRequests.mockResolvedValue({ data: { results: items } });
const file = new File(['x'], 'songs.tar');

async function choose() {
	await fireEvent.change(screen.getByLabelText(/^File/), { target: { files: [file] } });
}

beforeEach(() => {
	vi.clearAllMocks();
	listed();
	importexport.requestImport.mockResolvedValue({});
});

describe('FilesPanel', () => {
	it('takes a file off the list only when the server removed it', async () => {
		listed(request({}));
		importexport.remove.mockRejectedValueOnce(new Error('away')).mockResolvedValueOnce({});
		render(FilesPanel);
		await fireEvent.click(await screen.findByText(m.files_remove()));
		expect(await screen.findByText(m.files_remove_failed())).toBeInTheDocument();
		expect(screen.getByText(m.files_download())).toBeInTheDocument();
		await fireEvent.click(screen.getByText(m.files_remove()));
		await waitFor(() => expect(screen.queryByText(m.files_download())).toBeNull());
		expect(importexport.remove).toHaveBeenCalledWith('r1');
	});

	it('does not offer to remove a file that is still being made', async () => {
		listed(request({ is_complete: false }));
		render(FilesPanel);
		expect(await screen.findByText(m.files_waiting())).toBeInTheDocument();
		expect(screen.queryByText(m.files_remove())).toBeNull();
	});

	it('takes out every collection at once and shows the new file in the list', async () => {
		importexport.requestExport.mockResolvedValue({});
		render(FilesPanel);
		await screen.findByText(m.files_none());
		listed(request({ is_complete: false }));
		await fireEvent.click(screen.getByText(m.takeout_all()));
		expect(importexport.requestExport).toHaveBeenCalledWith('folders', undefined);
		expect(await screen.findByText(m.files_waiting())).toBeInTheDocument();
	});

	it('puts a file from a stick where it belongs, without a question', async () => {
		render(FilesPanel);
		await choose();
		await fireEvent.click(screen.getByText('Bring in'));
		expect(importexport.requestImport).toHaveBeenCalledWith(file, { type: 'auto' });
	});

	it('says what was new and what was here before', async () => {
		listed(
			request({
				request_type: 'import',
				ie_metadata: { type: 'auto', new: 2, new_notes: 5, new_beside: 3, known: 7 }
			})
		);
		render(FilesPanel);
		expect(
			await screen.findByText(
				`${m.files_import_count({ new: '2', notes: '5', known: '7' })} ${m.files_import_beside({ count: '3' })}`
			)
		).toBeInTheDocument();
	});

	it('makes a private new collection unless the person says otherwise', async () => {
		render(FilesPanel);
		await choose();
		await fireEvent.change(screen.getByLabelText(/^Put it in/), { target: { value: 'new' } });
		await fireEvent.click(screen.getByText('Bring in'));
		expect(importexport.requestImport).toHaveBeenCalledWith(file, {
			type: 'group',
			is_public: false
		});
	});

	it('offers only collections in which the person can add', async () => {
		render(FilesPanel);
		expect(screen.queryByRole('option', { name: 'Only listening' })).toBeNull();
		await choose();
		await fireEvent.change(screen.getByLabelText(/^Put it in/), { target: { value: '2' } });
		await fireEvent.click(screen.getByText('Bring in'));
		expect(importexport.requestImport).toHaveBeenCalledWith(file, {
			type: 'archive',
			import_into_group: 2
		});
	});

	it('gives a finished export a download link', async () => {
		listed(request({}));
		render(FilesPanel);
		expect(await screen.findByText('Download')).toHaveAttribute('href', '/files/a.tar');
	});

	it('explains a file that it cannot read, and offers no download', async () => {
		listed(request({ request_type: 'import', is_authorized: false, detail: 'bad_file' }));
		render(FilesPanel);
		expect(await screen.findByText(/not a complete export/)).toBeInTheDocument();
		expect(screen.queryByText('Download')).toBeNull();
	});

	it('looks again until a waiting request is finished', async () => {
		vi.useFakeTimers();
		listed(request({ is_complete: false }));
		render(FilesPanel);
		await vi.advanceTimersByTimeAsync(0);
		listed(request({}));
		await vi.advanceTimersByTimeAsync(5_000);
		expect(screen.getByText('Download')).toBeInTheDocument();
		await vi.advanceTimersByTimeAsync(60_000);
		expect(importexport.listRequests).toHaveBeenCalledTimes(2);
		vi.useRealTimers();
	});

	it('keeps the file when sending fails', async () => {
		importexport.requestImport.mockRejectedValue(new Error('500'));
		render(FilesPanel);
		await choose();
		await fireEvent.click(screen.getByText('Bring in'));
		await waitFor(() => expect(screen.getByRole('alert')).toBeInTheDocument());
		await fireEvent.click(screen.getByText('Bring in'));
		expect(importexport.requestImport).toHaveBeenCalledTimes(2);
	});
});
