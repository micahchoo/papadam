import { describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/svelte';

vi.mock('#lib/stores.ts', async () => ({
	dateLocale: (await import('svelte/store')).readable('en')
}));

import ActivityPanel from './ActivityPanel.svelte';

const today = new Date().toISOString().slice(0, 10);

async function open(load: () => Promise<{ data: { created_date: string; total: number }[] }>) {
	const { container } = render(ActivityPanel, {
		title: 'Activity',
		sources: [{ label: 'recordings', load }]
	});
	const panel = container.querySelector('details') as HTMLDetailsElement;
	panel.open = true;
	await fireEvent(panel, new Event('toggle'));
}

describe('ActivityPanel', () => {
	it('asks the server for nothing until it is opened', () => {
		const load = vi.fn();
		render(ActivityPanel, { title: 'Activity', sources: [{ label: 'recordings', load }] });
		expect(load).not.toHaveBeenCalled();
	});

	it('shows the sum of all days, not the number of days', async () => {
		await open(() =>
			Promise.resolve({
				data: [
					{ created_date: '2026-01-01', total: 4 },
					{ created_date: today, total: 3 }
				]
			})
		);
		expect(await screen.findByText('7')).toBeInTheDocument();
		expect(screen.getByRole('slider', { name: /recordings/ })).toBeInTheDocument();
	});

	it('gives the number of a column to a person who uses the keyboard', async () => {
		await open(() => Promise.resolve({ data: [{ created_date: today, total: 12 }] }));
		await fireEvent.keyDown(await screen.findByRole('slider'), { key: 'ArrowLeft' });
		expect(screen.getByRole('slider').getAttribute('aria-valuetext')).toMatch(/^12, /);
	});

	it('shows a zero and no chart when there is nothing', async () => {
		await open(() => Promise.resolve({ data: [] }));
		expect(await screen.findByText('0')).toBeInTheDocument();
		expect(screen.queryByRole('slider')).toBeNull();
	});

	it('says that it failed and can try again', async () => {
		const load = vi
			.fn()
			.mockRejectedValueOnce(new Error('500'))
			.mockResolvedValue({ data: [{ created_date: today, total: 5 }] });
		await open(load);
		await fireEvent.click(await screen.findByText('Try again'));
		expect(await screen.findByRole('slider')).toBeInTheDocument();
	});
});
