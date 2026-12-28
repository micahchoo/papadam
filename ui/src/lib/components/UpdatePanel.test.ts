import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/svelte';

const stats = vi.hoisted(() => ({ update: vi.fn(), wishUpdate: vi.fn() }));
vi.mock('#lib/api.ts', () => ({ stats }));

import * as m from '#lib/i18n/messages.js';
import UpdatePanel from './UpdatePanel.svelte';

const told = (over: object = {}) => ({
	data: {
		ready: true,
		wish: '',
		state: '',
		at: 0,
		version: 'abc 2026-12-28',
		count: 2,
		news: ['a map'],
		...over
	}
});
const next = () => vi.advanceTimersByTimeAsync(4000);

beforeEach(() => {
	vi.resetAllMocks();
	vi.useFakeTimers();
});
afterEach(() => vi.useRealTimers());

async function open(over: object = {}) {
	stats.update.mockResolvedValueOnce(told(over));
	render(UpdatePanel);
	await vi.advanceTimersByTimeAsync(0);
}

describe('UpdatePanel', () => {
	it('tells each step, also while the site itself is away', async () => {
		await open();
		expect(screen.getByText('a map')).toBeInTheDocument();
		stats.wishUpdate.mockResolvedValue({});
		stats.update.mockResolvedValueOnce(told({ wish: 'update' }));
		await fireEvent.click(screen.getByText(m.update_do()));
		await vi.advanceTimersByTimeAsync(0);
		expect(stats.wishUpdate).toHaveBeenCalledWith('update');
		expect(screen.getByText(m.update_wish())).toBeInTheDocument();
		expect(screen.queryByText(m.update_do()), 'one wish is enough').toBeNull();
		stats.update.mockResolvedValueOnce(told({ state: 'updating' }));
		await next();
		expect(screen.getByText(m.update_updating())).toBeInTheDocument();
		stats.update.mockRejectedValueOnce(new Error('away'));
		await next();
		expect(screen.getByText(m.update_away())).toBeInTheDocument();
		stats.update.mockResolvedValueOnce(told({ state: 'done', count: 0, news: [] }));
		await next();
		expect(screen.getByText(m.update_done())).toBeInTheDocument();
	});

	it('says how to turn the button on when nobody listens', async () => {
		await open({ ready: false });
		expect(screen.getByText('./scripts/update.sh --button')).toBeInTheDocument();
		expect(screen.queryByText(m.update_do())).toBeNull();
	});

	it.each([
		['backup_failed', m.update_backup_failed],
		['went_back', m.update_went_back],
		['failed', m.update_failed]
	])('says what happened after %s, and lets the person try again', async (state, words) => {
		await open({ state });
		expect(screen.getByText(words())).toBeInTheDocument();
		expect(screen.getByText(m.update_do())).toBeInTheDocument();
	});

	it('does not call an old update news', async () => {
		await open({ state: 'done', count: 0, news: [] });
		expect(screen.queryByText(m.update_done())).toBeNull();
		expect(screen.getByText(m.update_nothing())).toBeInTheDocument();
	});
});
