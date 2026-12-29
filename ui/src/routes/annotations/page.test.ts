import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/svelte';

const api = vi.hoisted(() => ({ list: vi.fn(), groups: vi.fn() }));
vi.mock('#lib/api.ts', () => ({ annotations: { list: api.list }, groups: { list: api.groups } }));

import { page } from '$app/state';
import * as m from '#lib/i18n/messages.js';
import { answersByHand } from '../../../tests/mocks/answers';
import Notes from './+page.svelte';

const note = (text: string) => ({
	uuid: text,
	annotation_text: text,
	annotation_type: 'text',
	tags: [],
	created_at: '2026-01-01T00:00:00Z'
});
const found = (text: string, next: string | null = null) => ({ results: [note(text)], next });
let answers = answersByHand();

beforeEach(() => {
	vi.resetAllMocks();
	Object.assign(page, { url: new URL('http://localhost/annotations') });
	answers = answersByHand();
	api.list.mockImplementation(answers.ask);
	api.groups.mockResolvedValue({ data: { results: [{ id: 4, name: 'Songs' }] } });
});

const type = (value: string) => fireEvent.input(screen.getByRole('textbox'), { target: { value } });
const asked = (count: number) => waitFor(() => expect(api.list).toHaveBeenCalledTimes(count));

describe('the list of notes', () => {
	it('keeps the newer search when the answer to an earlier one is late', async () => {
		render(Notes);
		await answers.give(0, found('first'));
		await type('rai');
		await asked(2);
		await type('rain');
		await asked(3);
		await answers.give(2, found('about rain'));
		await answers.give(1, found('about rai'));
		expect(screen.getByText('about rain')).toBeTruthy();
		expect(screen.queryByText('about rai')).toBeNull();
	});

	it('goes on waiting for the newer search, and does not tell that an earlier one failed', async () => {
		render(Notes);
		await type('rai');
		await asked(2);
		await answers.fail(0);
		expect(screen.getByText(m.activity_loading())).toBeTruthy();
		await type('rain');
		await asked(3);
		await answers.fail(1);
		expect(screen.queryByText(m.notes_failed())).toBeNull();
		await answers.give(2, found('about rain'));
		expect(screen.getByText('about rain')).toBeTruthy();
	});

	it('does not add more of the earlier list to a new choice', async () => {
		render(Notes);
		await answers.give(0, found('first', 'more'));
		await fireEvent.click(screen.getByRole('button', { name: m.search_more() }));
		await fireEvent.change(screen.getAllByRole('combobox')[1] as HTMLElement, {
			target: { value: 'audio' }
		});
		await answers.give(2, found('spoken'));
		await answers.give(1, found('second'));
		expect(screen.getByText('spoken')).toBeTruthy();
		expect(screen.queryByText('second')).toBeNull();
	});
});
