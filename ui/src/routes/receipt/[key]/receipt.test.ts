import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/svelte';

const api = vi.hoisted(() => ({ get: vi.fn(), ask: vi.fn() }));
vi.mock('#lib/api.ts', () => ({
	receipts: api,
	takeBack: { ask: vi.fn() },
	isAxiosError: (e: { response?: unknown }) => Boolean(e.response)
}));

import { page } from '$app/state';
import * as m from '#lib/i18n/messages.js';
import Paper from './+page.svelte';

beforeEach(() => {
	vi.resetAllMocks();
	localStorage.clear();
	Object.assign(page, { params: { key: 'k1' } });
	api.get.mockResolvedValue({
		data: { uuid: 'u', name: 'My flood', speaker: 'Asha', place: 'Songs', upload: '', warning: '' }
	});
});

describe('the paper of the speaker', () => {
	it('lets a person without an account ask to take their story away', async () => {
		api.ask.mockResolvedValue({ data: { uuid: 'asked-1' } });
		render(Paper);
		expect(await screen.findByRole('heading', { name: 'My flood' })).toBeTruthy();
		await fireEvent.input(screen.getByLabelText(m.take_back_who()), { target: { value: 'Asha' } });
		await fireEvent.click(screen.getByRole('button', { name: m.take_back_ask() }));
		expect(api.ask).toHaveBeenCalledWith('k1', 'take_back', 'Asha', '');
		expect((await screen.findByRole('link', { name: /asked-1/ })).getAttribute('href')).toContain(
			'/take-back/asked-1'
		);
	});

	it('says so when the paper is useless, and something else when the network is away', async () => {
		api.get.mockRejectedValueOnce({ response: { status: 404 } }).mockRejectedValueOnce(new Error());
		render(Paper);
		expect((await screen.findByRole('alert')).textContent).toBe(m.receipt_unknown());
		await fireEvent.click(screen.getByRole('button', { name: m.activity_again() }));
		expect((await screen.findByRole('alert')).textContent).toBe(m.join_failed());
	});
});
