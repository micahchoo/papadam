import { expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/svelte';

const { list } = vi.hoisted(() => ({ list: vi.fn() }));
vi.mock('#lib/api.ts', () => ({ groups: { list }, auth: {} }));

import type { Me } from '#lib/api.ts';
import * as m from '#lib/i18n/messages.js';
import { currentUser } from '#lib/stores.ts';
import { answersByHand } from '../../../tests/mocks/answers';
import Collections from './+page.svelte';

const collection = (id: number, name: string) => ({ id, name, description: '', is_public: true });

it('shows the collections of the tab that is open, also when the other answer is late', async () => {
	const answers = answersByHand();
	list.mockImplementation(answers.ask);
	currentUser.set({ id: 'me', username: 'asha', groups: [] } as unknown as Me);
	render(Collections);
	await fireEvent.click(screen.getByRole('tab', { name: m.collections_tab_discover() }));
	await answers.give(1, { results: [collection(2, 'To discover')], next: 'more' });
	await answers.give(0, { results: [collection(1, 'My own')], next: null });
	expect(screen.getByText('To discover')).toBeTruthy();
	expect(screen.queryByText('My own')).toBeNull();

	await fireEvent.click(screen.getByRole('button', { name: m.collections_load_more() }));
	await fireEvent.click(screen.getByRole('tab', { name: m.collections_tab_mine() }));
	await answers.give(3, { results: [collection(1, 'My own')], next: null });
	await answers.give(2, { results: [collection(3, 'More to discover')], next: null });
	expect(screen.getByText('My own')).toBeTruthy();
	expect(screen.queryByText('More to discover')).toBeNull();
});
