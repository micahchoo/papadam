import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/svelte';

const stats = vi.hoisted(() => ({ health: vi.fn() }));
vi.mock('#lib/api.ts', () => ({ stats }));
vi.mock('#lib/stores.ts', async () => ({
	dateLocale: (await import('svelte/store')).readable('en')
}));

import HealthPanel from './HealthPanel.svelte';

beforeEach(() => vi.resetAllMocks());

describe('HealthPanel', () => {
	it('says what is wrong in words, also when a check gave no number', async () => {
		stats.health.mockResolvedValue({
			data: [
				{ name: 'conversions', state: 'bad', number: 3 },
				{ name: 'disk', state: 'bad' },
				{ name: 'backup', state: 'off' }
			]
		});
		render(HealthPanel);
		expect(await screen.findByText(/3 recordings/)).toBeInTheDocument();
		expect(screen.getByText(/could not be checked/)).toBeInTheDocument();
		expect(document.body.textContent).not.toMatch(/undefined|NaN|1970/);
	});

	it('shows what is largest, and keeps a closed collection closed', async () => {
		stats.health.mockResolvedValue({
			data: [
				{
					name: 'disk',
					state: 'bad',
					number: 12,
					items: [
						{ recording: 'Flood', collection: 'Songs', size: 2_500_000, link: '/groups/1/media/a' },
						{ recording: '', collection: 'Private', size: 0, link: '' }
					]
				}
			]
		});
		render(HealthPanel);
		expect(await screen.findByRole('link', { name: 'Flood' })).toHaveAttribute(
			'href',
			expect.stringMatching(/groups\/1\/media\/a$/)
		);
		expect(screen.getAllByRole('link')).toHaveLength(1);
		expect(document.body.textContent).toMatch(/2\.5/);
		expect(document.body.textContent).toMatch(/Private/);
	});

	it('tells a backup that lacks some files from a backup that failed', async () => {
		const backup = { name: 'backup', state: 'bad', at: '2026-01-31T01:00:00Z' };
		stats.health.mockResolvedValueOnce({ data: [{ ...backup, number: 2 }] });
		const { unmount } = render(HealthPanel);
		expect(await screen.findByText(/not complete.*: 2\./)).toBeInTheDocument();
		unmount();
		stats.health.mockResolvedValueOnce({ data: [backup] });
		render(HealthPanel);
		expect(await screen.findByText(/failed or is too old/)).toBeInTheDocument();
	});

	it('does not look healthy when the server does not answer', async () => {
		stats.health
			.mockRejectedValueOnce(new Error('offline'))
			.mockResolvedValue({ data: [{ name: 'storage', state: 'good' }] });
		render(HealthPanel);
		expect(await screen.findByRole('alert')).toBeInTheDocument();
		await fireEvent.click(screen.getByRole('button'));
		expect(await screen.findByText('✓')).toBeInTheDocument();
	});
});
