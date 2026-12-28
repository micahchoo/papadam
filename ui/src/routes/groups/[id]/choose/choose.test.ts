import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/svelte';

const api = vi.hoisted(() => ({ get: vi.fn(), changeMany: vi.fn(), speakers: vi.fn() }));
vi.mock('#lib/api.ts', () => ({ groups: api, languages: vi.fn() }));
const kept = vi.hoisted(() => ({ allRecordings: vi.fn() }));
vi.mock('#lib/keep.ts', () => kept);
vi.mock('#lib/stores.ts', async () => {
	const { readable } = await import('svelte/store');
	return {
		dateLocale: readable('en'),
		canChange: readable((_group: number, author?: number) => author === 1)
	};
});

import { page } from '$app/state';
import * as m from '#lib/i18n/messages.js';
import Choose from './+page.svelte';

const recording = (uuid: string, name: string, author = 1, more = {}) => ({
	uuid,
	name,
	speaker: '',
	happened: '',
	tags: [],
	created_by: { id: author },
	...more
});

beforeEach(() => {
	vi.resetAllMocks();
	Object.assign(page, { params: { id: '7' } });
	api.get.mockResolvedValue({ data: { id: 7, name: 'Songs' } });
	api.changeMany.mockResolvedValue({ data: { changed: 2 } });
	kept.allRecordings.mockResolvedValue([
		recording('a', 'Rain'),
		recording('b', 'River', 1, { speaker: 'Asha' }),
		recording('c', 'Of somebody else', 2)
	]);
});

const button = (name: string) => screen.getByRole<HTMLButtonElement>('button', { name });

describe('choosing many recordings', () => {
	it('sends only the fields that were filled in, for all that were chosen', async () => {
		render(Choose);
		await fireEvent.click(
			await screen.findByRole('button', { name: m.choose_all({ count: '2' }) })
		);
		expect(button(m.choose_do({ count: '2' })).disabled).toBe(true);
		await fireEvent.input(screen.getByLabelText(m.place_name()), { target: { value: ' Hampi ' } });
		await fireEvent.click(button(m.choose_do({ count: '2' })));
		expect(api.changeMany).toHaveBeenCalledWith(7, ['a', 'b'], { place: 'Hampi' });
		expect((await screen.findByRole('status')).textContent).toBe(m.choose_done({ count: '2' }));
	});

	it('does not offer a recording that this person may not change', async () => {
		render(Choose);
		await screen.findByText('Rain');
		expect(screen.queryByText('Of somebody else')).toBeNull();
	});

	it('keeps what was chosen while the person looks for another one', async () => {
		render(Choose);
		await fireEvent.click(await screen.findByRole('checkbox', { name: /Rain/ }));
		await fireEvent.input(screen.getByRole('searchbox'), { target: { value: 'asha' } });
		expect(screen.queryByText('Rain')).toBeNull();
		await fireEvent.click(screen.getByRole('checkbox', { name: /River/ }));
		expect(screen.getByText(m.choose_count({ count: '2' }))).toBeTruthy();
	});

	it('says that nothing changed when the server refuses, and keeps the choice', async () => {
		api.changeMany.mockRejectedValue(new Error('403'));
		render(Choose);
		await fireEvent.click(await screen.findByRole('checkbox', { name: /Rain/ }));
		await fireEvent.input(screen.getByLabelText(m.choose_tag()), { target: { value: 'song' } });
		await fireEvent.click(button(m.choose_do({ count: '1' })));
		await waitFor(() => expect(screen.getByRole('alert').textContent).toBe(m.choose_failed()));
		expect(screen.getByRole<HTMLInputElement>('checkbox', { name: /Rain/ }).checked).toBe(true);
	});
});
