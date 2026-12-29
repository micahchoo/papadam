/**
 * Unit tests for SearchSort.svelte
 */

import * as m from '#lib/i18n/messages.js';
import { vi, describe, it, expect } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/svelte';
import type { Writable } from 'svelte/store';

vi.mock('#lib/stores.ts', async () => {
	const { writable } = await import('svelte/store');
	return { selectedGroupMedia: writable([]), dateLocale: writable('en') };
});

const { list } = vi.hoisted(() => ({ list: vi.fn() }));
vi.mock('#lib/api.ts', () => ({ annotations: { list } }));

import { answersByHand } from '../../../tests/mocks/answers';
import { selectedGroupMedia } from '#lib/stores.ts';
import SearchSort from './SearchSort.svelte';

describe('SearchSort', () => {
	it('renders a search input with placeholder', () => {
		render(SearchSort);
		expect(screen.getByPlaceholderText(m.list_search())).toBeInTheDocument();
	});

	it('renders search-by dropdown with Name and Tags options', () => {
		render(SearchSort);
		expect(screen.getByRole('option', { name: 'Name' })).toBeInTheDocument();
		expect(screen.getByRole('option', { name: 'Tags' })).toBeInTheDocument();
	});

	it('renders sort order dropdown with all options', () => {
		render(SearchSort);
		expect(screen.getByRole('option', { name: m.list_newest() })).toBeInTheDocument();
		expect(screen.getByRole('option', { name: m.list_oldest() })).toBeInTheDocument();
		expect(screen.getByRole('option', { name: m.list_name_up() })).toBeInTheDocument();
		expect(screen.getByRole('option', { name: m.list_name_down() })).toBeInTheDocument();
	});

	it('renders media type filter dropdown with All/Audio/Video/Image', () => {
		render(SearchSort);
		const options = screen.getAllByRole('option');
		const labels = options.map((o) => o.textContent);
		expect(labels).toContain('All');
		expect(labels).toContain(m.search_kind_audio());
		expect(labels).toContain(m.search_kind_video());
		expect(labels).toContain(m.search_kind_image());
	});

	it('renders sort label text', () => {
		render(SearchSort);
		expect(screen.getByText(m.list_order())).toBeInTheDocument();
		expect(screen.getByText(m.list_kind())).toBeInTheDocument();
	});

	it('renders without error when store contains zero media items', () => {
		render(SearchSort);
		expect(screen.getByPlaceholderText(m.list_search())).toBeInTheDocument();
	});

	it('keeps the sound recordings when a person chooses Audio', async () => {
		const item = (name: string, file_extension: string) => ({
			name,
			file_extension,
			created_at: '2026-01-01T00:00:00Z',
			tags: []
		});
		(selectedGroupMedia as unknown as Writable<object[]>).set([
			item('song', 'audio/mpeg'),
			item('film', 'video/mp4')
		]);
		const shown: { filteredRecordings: { name: string }[] } = { filteredRecordings: [] };
		render(SearchSort, {
			props: {
				get filteredRecordings() {
					return shown.filteredRecordings as never;
				},
				set filteredRecordings(value) {
					shown.filteredRecordings = value ?? [];
				}
			}
		});
		await fireEvent.change(screen.getByLabelText(m.list_kind()), { target: { value: 'audio' } });
		expect(shown.filteredRecordings.map((r) => r.name)).toEqual(['song']);
	});

	it('offers a search of the whole collection once there is a word', async () => {
		render(SearchSort, { props: { groupId: 4 } });
		expect(screen.queryByRole('link')).toBeNull();
		await fireEvent.input(screen.getByPlaceholderText(m.list_search()), {
			target: { value: 'a&b' }
		});
		expect(screen.getByRole('link')).toHaveAttribute('href', '/search?q=a%26b&in=4');
	});

	it('shows no notes of an earlier search when its answer is late', async () => {
		const answers = answersByHand();
		list.mockImplementation(answers.ask);
		const note = (text: string) => ({
			uuid: text,
			annotation_text: text,
			annotation_type: 'text',
			tags: [],
			created_at: '2026-01-01T00:00:00Z'
		});
		render(SearchSort);
		await fireEvent.click(screen.getByRole('button', { name: m.list_notes() }));
		const type = (value: string) =>
			fireEvent.input(screen.getByPlaceholderText(m.list_search_notes()), { target: { value } });
		await type('rai');
		await waitFor(() => expect(list).toHaveBeenCalledTimes(1));
		await type('rain');
		await waitFor(() => expect(list).toHaveBeenCalledTimes(2));
		await answers.give(1, { results: [note('about rain')] });
		await answers.give(0, { results: [note('about rai')] });
		expect(screen.getByText('about rain')).toBeInTheDocument();
		expect(screen.queryByText('about rai')).toBeNull();

		await type('river');
		await waitFor(() => expect(list).toHaveBeenCalledTimes(3));
		await type('');
		await waitFor(() => expect(screen.queryByText(m.search_loading())).toBeNull());
		await answers.give(2, { results: [note('about the river')] });
		expect(screen.queryByText('about the river')).toBeNull();
	});
});
