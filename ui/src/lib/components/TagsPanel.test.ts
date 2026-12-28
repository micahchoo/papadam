import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, within } from '@testing-library/svelte';

const { tagGraph } = vi.hoisted(() => ({ tagGraph: vi.fn() }));
vi.mock('#lib/api.ts', () => ({ groups: { tagGraph } }));

import TagsPanel from './TagsPanel.svelte';

const graph = {
	nodes: [
		{ id: 1, name: 'song', value: 5 },
		{ id: 2, name: 'rain & wind', value: 3 },
		{ id: 3, name: 'food', value: 1 }
	],
	links: [{ source: 1, target: 2, value: 2 }]
};

async function open() {
	const { container } = render(TagsPanel, { groupId: 7 });
	const panel = container.querySelector('details') as HTMLDetailsElement;
	panel.open = true;
	await fireEvent(panel, new Event('toggle'));
}

beforeEach(() => {
	vi.clearAllMocks();
	tagGraph.mockResolvedValue({ data: graph });
});

describe('TagsPanel', () => {
	it('shows the tags that are used together with the chosen one, from either side', async () => {
		await open();
		await fireEvent.click(await screen.findByRole('button', { name: /rain & wind/ }));
		const partners = screen.getByText('Used together with').nextElementSibling as HTMLElement;
		expect(
			within(partners)
				.getAllByRole('button')
				.map((b) => b.textContent)
		).toEqual(['song 2']);
	});

	it('leads to the recordings of this collection, also when a tag has special signs', async () => {
		await open();
		await fireEvent.click(await screen.findByRole('button', { name: /rain & wind/ }));
		const link = new URL(screen.getByRole('link').getAttribute('href') ?? '', 'http://x');
		expect(link.searchParams.get('q')).toBe('rain & wind');
		expect(link.searchParams.get('in')).toBe('7');
	});

	it('says nothing about partners when there are none', async () => {
		await open();
		await fireEvent.click(await screen.findByRole('button', { name: /food/ }));
		expect(screen.queryByText('Used together with')).toBeNull();
	});

	it('says that it failed and can try again', async () => {
		tagGraph.mockRejectedValueOnce(new Error('500'));
		await open();
		await fireEvent.click(await screen.findByText('Try again'));
		expect(await screen.findByRole('button', { name: /song/ })).toBeInTheDocument();
	});
});
