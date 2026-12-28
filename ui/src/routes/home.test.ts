import { beforeEach, expect, it, vi } from 'vitest';
import { render, screen } from '@testing-library/svelte';
import type { archive } from '#lib/api.ts';

type Asked = NonNullable<Parameters<typeof archive.list>[0]>;

const { list } = vi.hoisted(() => ({ list: vi.fn() }));
vi.mock('#lib/api.ts', () => ({
	archive: { list },
	groups: { list: () => Promise.resolve({ data: { results: [] } }) }
}));

import * as m from '#lib/i18n/messages.js';
import Page from './+page.svelte';

/** Recording 1 is the oldest, as in an archive */
let archived: { uuid: string; name: string; created_at: string }[];

beforeEach(() => {
	archived = [];
	// As the server does it: the oldest first, unless a page asks for the newest
	list.mockImplementation(({ order, page_size = 50 }: Asked) => {
		const all = order === 'newest' ? [...archived].reverse() : archived;
		return Promise.resolve({ data: { results: all.slice(0, page_size), next: null } });
	});
});

const fill = (many: number): void => {
	archived = Array.from({ length: many }, (_, i) => ({
		uuid: `u${i + 1}`,
		name: `Recording ${i + 1}`,
		created_at: new Date(Date.UTC(2026, 0, i + 1)).toISOString(),
		group: { id: 5, name: 'Voices' },
		tags: [],
		file_extension: 'audio/mpeg'
	}));
};

it('shows the newest recordings, the last one first, however large the archive is', async () => {
	fill(120);
	render(Page);
	const shown = (await screen.findAllByRole('link', { name: /^Recording/ })).map((a) =>
		a.textContent.trim()
	);
	const newest = archived.map((r) => r.name).reverse();
	expect(shown).toEqual(newest.slice(0, shown.length));
});

it('asks for no more recordings than it shows', async () => {
	fill(120);
	render(Page);
	const shown = await screen.findAllByRole('link', { name: /^Recording/ });
	const answer = (await list.mock.results[0]?.value) as { data: { results: unknown[] } };
	expect(answer.data.results).toHaveLength(shown.length);
});

it('says so when there is no recording', async () => {
	render(Page);
	expect(await screen.findByText(m.home_none())).toBeInTheDocument();
});
