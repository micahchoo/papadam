/**
 * Unit tests for SearchSort.svelte
 */

import { vi, describe, it, expect } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/svelte';
import type { Writable } from 'svelte/store';

vi.mock('$lib/stores', async () => {
	const { writable } = await import('svelte/store');
	return { selectedGroupMedia: writable([]), dateLocale: writable('en') };
});

import { selectedGroupMedia } from '$lib/stores';
import SearchSort from './SearchSort.svelte';

describe('SearchSort', () => {
	it('renders a search input with placeholder', () => {
		render(SearchSort);
		expect(screen.getByPlaceholderText('Search...')).toBeInTheDocument();
	});

	it('renders search-by dropdown with Name and Tags options', () => {
		render(SearchSort);
		expect(screen.getByRole('option', { name: 'Name' })).toBeInTheDocument();
		expect(screen.getByRole('option', { name: 'Tags' })).toBeInTheDocument();
	});

	it('renders sort order dropdown with all options', () => {
		render(SearchSort);
		expect(screen.getByRole('option', { name: 'Newest to Oldest' })).toBeInTheDocument();
		expect(screen.getByRole('option', { name: 'Oldest to Newest' })).toBeInTheDocument();
		expect(screen.getByRole('option', { name: 'Name Ascending' })).toBeInTheDocument();
		expect(screen.getByRole('option', { name: 'Name Descending' })).toBeInTheDocument();
	});

	it('renders media type filter dropdown with All/Audio/Video/Image', () => {
		render(SearchSort);
		const options = screen.getAllByRole('option');
		const labels = options.map((o) => o.textContent);
		expect(labels).toContain('All');
		expect(labels).toContain('Audio');
		expect(labels).toContain('Video');
		expect(labels).toContain('Image');
	});

	it('renders sort label text', () => {
		render(SearchSort);
		expect(screen.getByText('Sort:')).toBeInTheDocument();
		expect(screen.getByText('Type:')).toBeInTheDocument();
	});

	it('renders without error when store contains zero media items', () => {
		render(SearchSort);
		expect(screen.getByPlaceholderText('Search...')).toBeInTheDocument();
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
		await fireEvent.change(screen.getByLabelText('Type:'), { target: { value: 'audio' } });
		expect(shown.filteredRecordings.map((r) => r.name)).toEqual(['song']);
	});

	it('offers a search of the whole collection once there is a word', async () => {
		render(SearchSort, { props: { groupId: 4 } });
		expect(screen.queryByRole('link')).toBeNull();
		await fireEvent.input(screen.getByPlaceholderText('Search...'), { target: { value: 'a&b' } });
		expect(screen.getByRole('link')).toHaveAttribute('href', '/search?q=a%26b&in=4');
	});
});
