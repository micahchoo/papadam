import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/svelte';
import type { Writable } from 'svelte/store';

const { list, get, goto, saved } = vi.hoisted(() => ({
	list: vi.fn(),
	get: vi.fn(),
	goto: vi.fn(),
	saved: { list: vi.fn(), save: vi.fn(), remove: vi.fn() }
}));
vi.mock('$lib/api', () => ({ archive: { list }, groups: { get }, savedSearches: saved }));
vi.mock('$app/navigation', () => ({ goto }));
vi.mock('$app/stores', async () => {
	const { writable } = await import('svelte/store');
	return { page: writable({ url: new URL('http://localhost/search') }) };
});
vi.mock('$lib/stores', async () => {
	const { writable } = await import('svelte/store');
	return {
		currentUser: writable({ groups: [{ id: 2, name: 'My songs' }] }),
		dateLocale: writable('en')
	};
});

import * as m from '$lib/i18n/messages';
import { page } from '$app/stores';
import Page from './+page.svelte';

const at = (query: string) =>
	(page as unknown as Writable<{ url: URL }>).set({
		url: new URL(`http://localhost/search${query}`)
	});
const song = (name: string) => ({
	uuid: name,
	name,
	group: { id: 5, name: 'Voices' },
	created_at: '2026-01-01T00:00:00Z',
	tags: []
});
const answer = (names: string[], next: string | null = null) => ({
	data: { results: names.map(song), count: names.length, next }
});

beforeEach(() => {
	vi.clearAllMocks();
	list.mockResolvedValue(answer([]));
	saved.list.mockResolvedValue({ data: [] });
	get.mockResolvedValue({ data: { name: 'World Voices' } });
});

describe('search page', () => {
	it('asks nothing before there is a word', () => {
		at('');
		render(Page);
		expect(list).not.toHaveBeenCalled();
	});

	it('runs the search that the address holds', async () => {
		at('?q=rain&in=2&kind=audio');
		list.mockResolvedValue(answer(['Rain song']));
		render(Page);
		expect(await screen.findByText('Rain song')).toBeInTheDocument();
		expect(list).toHaveBeenCalledWith(
			expect.objectContaining({
				search: 'rain',
				mediaType: 'audio',
				searchFrom: 'selected_collections',
				searchCollections: '2'
			})
		);
	});

	it('names a chosen collection that the person is not in', async () => {
		at('?q=rain&in=9');
		render(Page);
		expect(await screen.findByRole('option', { name: 'World Voices' })).toBeInTheDocument();
	});

	it('ignores a kind that does not exist', () => {
		at('?q=rain&kind=smell');
		render(Page);
		expect(list.mock.calls[0]?.[0]).not.toHaveProperty('mediaType');
	});

	it('puts a new search in the address', async () => {
		at('?in=mine');
		render(Page);
		await fireEvent.input(screen.getByRole('searchbox'), { target: { value: ' a&b ' } });
		await fireEvent.click(screen.getByRole('button', { name: 'Search' }));
		expect(goto).toHaveBeenCalledWith('/search?q=a%26b&in=mine', expect.anything());
	});

	it('does not let a slow old answer replace a newer one', async () => {
		let slow: (value: unknown) => void = () => undefined;
		list.mockReturnValueOnce(new Promise((resolve) => (slow = resolve)));
		at('?q=old');
		render(Page);
		list.mockResolvedValueOnce(answer(['New song']));
		at('?q=new');
		expect(await screen.findByText('New song')).toBeInTheDocument();
		slow(answer(['Old song']));
		await Promise.resolve();
		expect(screen.queryByText('Old song')).toBeNull();
	});

	it('says so when nothing is found, and when the search fails', async () => {
		at('?q=snow');
		render(Page);
		expect(await screen.findByText(/Nothing found/)).toBeInTheDocument();
		list.mockRejectedValueOnce(new Error('500'));
		at('?q=rain');
		expect(await screen.findByRole('alert')).toBeInTheDocument();
	});

	it('shows everything of one speaker without a word to search for', async () => {
		at('?speaker=Asha&in=2');
		list.mockResolvedValue(answer(['Rain']));
		render(Page);
		expect(await screen.findByRole('link', { name: 'Rain' })).toBeInTheDocument();
		expect(screen.getByRole('heading', { name: 'Asha' })).toBeInTheDocument();
		expect(list).toHaveBeenCalledWith(
			expect.objectContaining({ speaker: 'Asha', searchCollections: '2' })
		);
		expect(list.mock.calls[0]?.[0]).not.toHaveProperty('search');
	});

	it('leaves the speaker again, but stays in the collection', async () => {
		at('?speaker=Asha&in=2');
		render(Page);
		await fireEvent.click(screen.getByRole('button', { name: m.search_show_all() }));
		expect(goto).toHaveBeenCalledWith('/search?in=2', expect.anything());
	});

	it('keeps a search under a name, and opens it again by touch', async () => {
		at('?q=rain&year=1974');
		list.mockResolvedValue(answer(['Rain song']));
		saved.save.mockResolvedValue({ data: { id: 1, name: 'Old rain', query: 'q=rain&year=1974' } });
		render(Page);
		expect(list).toHaveBeenCalledWith(expect.objectContaining({ search: 'rain', year: '1974' }));
		await fireEvent.click(await screen.findByRole('button', { name: m.saved_button() }));
		await fireEvent.input(screen.getByLabelText(m.saved_name()), {
			target: { value: ' Old rain ' }
		});
		await fireEvent.click(screen.getByRole('button', { name: m.saved_keep() }));
		expect(saved.save).toHaveBeenCalledWith('Old rain', 'q=rain&year=1974');
		expect(await screen.findByRole('link', { name: 'Old rain' })).toHaveAttribute(
			'href',
			'/search?q=rain&year=1974'
		);
		// It is kept already: nothing more to do
		expect(screen.queryByRole('button', { name: m.saved_button() })).toBeNull();
	});

	it('keeps the name when the search was not saved', async () => {
		at('?q=rain');
		saved.save.mockRejectedValue(new Error('offline'));
		render(Page);
		await fireEvent.click(await screen.findByRole('button', { name: m.saved_button() }));
		await fireEvent.input(screen.getByLabelText(m.saved_name()), { target: { value: 'Rain' } });
		await fireEvent.click(screen.getByRole('button', { name: m.saved_keep() }));
		expect(await screen.findByRole('alert')).toBeInTheDocument();
		expect(screen.getByLabelText(m.saved_name())).toHaveValue('Rain');
	});
});
