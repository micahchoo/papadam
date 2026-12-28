import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/svelte';

const numbers = vi.hoisted(() => ({ helped: vi.fn(), help: vi.fn(), stopHelp: vi.fn() }));
vi.mock('#lib/api.ts', () => ({ numbers }));
const askNumbers = vi.hoisted(() => vi.fn());
vi.mock('#lib/numbers.ts', async (original) => ({ ...(await original<object>()), askNumbers }));

import * as m from '#lib/i18n/messages.js';
import Page from './+page.svelte';

const river = { id: 1, link: 'https://river.example/numbers/a' };
const hill = { id: 2, link: 'https://hill.example/numbers/b' };
const said = (name: string, recordings: number, bad: string[] = []) => ({
	name,
	recordings,
	new_recordings: 1,
	people: 1,
	newest: '2026-12-01',
	bad
});

describe('archives I help', () => {
	beforeEach(() => {
		vi.resetAllMocks();
		numbers.helped.mockResolvedValue({ data: [river, hill] });
		askNumbers.mockImplementation((link: string) =>
			Promise.resolve(link === river.link ? said('River', 5) : said('Hill', 7, ['backup']))
		);
	});

	it('adds the numbers together and names what needs help', async () => {
		render(Page);
		expect(
			await screen.findByText(m.nums_together({ archives: '2', recordings: '12', fresh: '2' }))
		).toBeInTheDocument();
		expect(screen.getByText(/Needs help: Backup/)).toBeInTheDocument();
		const names = screen.getAllByRole('heading', { level: 2 }).map((h) => h.textContent);
		expect(names).toEqual(['Hill', 'River']);
	});

	it('shows the others when one does not answer', async () => {
		askNumbers.mockImplementation((link: string) =>
			Promise.resolve(link === river.link ? null : said('Hill', 7))
		);
		render(Page);
		expect(await screen.findByText(/did not answer/)).toBeInTheDocument();
		expect(await screen.findByRole('heading', { name: 'Hill' })).toBeInTheDocument();
		expect(screen.getByRole('heading', { name: 'river.example' })).toBeInTheDocument();
	});

	it('does not send a link that has no numbers', async () => {
		render(Page);
		await fireEvent.input(await screen.findByLabelText(m.nums_link()), {
			target: { value: 'https://river.example/' }
		});
		await fireEvent.click(screen.getByRole('button', { name: m.nums_add() }));
		expect(await screen.findByRole('alert')).toHaveTextContent(m.nums_no_link());
		expect(numbers.help).not.toHaveBeenCalled();
	});

	it('takes one off the list', async () => {
		numbers.stopHelp.mockResolvedValue({});
		render(Page);
		await fireEvent.click(await screen.findByRole('button', { name: /River/ }));
		expect(numbers.stopHelp).toHaveBeenCalledWith(river.id);
		expect(screen.queryByRole('heading', { name: 'River' })).not.toBeInTheDocument();
	});
});
