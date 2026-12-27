import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/svelte';

const stats = vi.hoisted(() => ({ health: vi.fn() }));
vi.mock('$lib/api', () => ({ stats }));
vi.mock('$lib/stores', async () => ({ dateLocale: (await import('svelte/store')).readable('en') }));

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

	it('does not look healthy when the server does not answer', async () => {
		stats.health.mockRejectedValueOnce(new Error('offline')).mockResolvedValue({ data: [{ name: 'storage', state: 'good' }] });
		render(HealthPanel);
		expect(await screen.findByRole('alert')).toBeInTheDocument();
		await fireEvent.click(screen.getByRole('button'));
		expect(await screen.findByText('✓')).toBeInTheDocument();
	});
});
