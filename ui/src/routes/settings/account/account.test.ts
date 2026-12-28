import { expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/svelte';

vi.mock('#lib/api.ts', () => ({
	auth: {},
	me: { hello: () => Promise.reject(new Error('none')) },
	fieldError: () => null
}));
vi.mock('$app/navigation', () => ({ goto: vi.fn() }));

import type { Me } from '#lib/api.ts';
import * as m from '#lib/i18n/messages.js';
import { currentUser } from '#lib/stores.ts';
import Account from './+page.svelte';

const asha: Me = {
	is_superuser: false,
	users_count: 1,
	groups: [],
	id: '1',
	username: 'asha',
	first_name: 'Asha',
	last_name: 'K',
	email: 'a@x.test'
};

it('shows a name that changed after the last visit, and keeps what the person types', async () => {
	currentUser.set(asha);
	render(Account);
	const [first, last] = [m.account_first_name(), m.account_last_name()].map((label) =>
		screen.getByLabelText(label)
	);
	await waitFor(() => expect(first).toHaveValue('Asha'));
	await fireEvent.input(last as HTMLElement, { target: { value: 'Kumar' } });
	currentUser.set({ ...asha, first_name: 'Aasha', last_name: 'Other' });
	await waitFor(() => expect(first).toHaveValue('Aasha'));
	expect(last).toHaveValue('Kumar');
});
