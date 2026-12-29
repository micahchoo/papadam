import { beforeEach, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/svelte';
import axios from 'axios';
import type { InternalAxiosRequestConfig } from 'axios';
import { page } from '$app/state';
import type { Me, Member, Role } from '#lib/api.ts';
import * as m from '#lib/i18n/messages.js';

const person = (id: string, role: Role): Member => ({
	id,
	username: id,
	first_name: '',
	last_name: '',
	role
});
const group = (users: Member[]) => ({ id: 3, name: 'Songs', is_public: true, users });
const me = (role?: Role) =>
	({
		...person('me', role ?? 'listener'),
		groups: role ? [{ id: 3, name: 'Songs', is_public: true, role }] : []
	}) as unknown as Me;

/** The server: one collection, its people, and who is signed in */
let users: Member[] = [];
let askedWho = 0;
axios.defaults.adapter = (config: InternalAxiosRequestConfig) => {
	const answer = (data: unknown) =>
		Promise.resolve({ data, status: 200, statusText: '', headers: {}, config });
	const url = config.url ?? '';
	if (url === '/auth/users/me/') {
		askedWho += 1;
		return answer(me(users.find((u) => u.id === 'me')?.role));
	}
	if (url === '/api/v1/group/3/') return answer(group(users));
	if (url === '/api/v1/archive/') return answer({ results: [], next: null });
	if (url.includes('set_role')) {
		const sent = JSON.parse(String(config.data)) as { user: string; role: Role };
		users = users.map((u) => (u.id === sent.user ? { ...u, role: sent.role } : u));
		return answer(group(users));
	}
	if (url.includes('join')) {
		users = [...users, person('me', 'listener')];
		return answer(group(users));
	}
	return Promise.reject(new Error(`no ${url}`));
};
vi.stubGlobal('fetch', () => Promise.resolve(new Response('{}')));

// Only now: api.ts takes the server from above when it loads
const { currentUser, selectedGroup } = await import('#lib/stores.ts');
const { default: Collection } = await import('./+page.svelte');

beforeEach(() => {
	askedWho = 0;
	selectedGroup.set(null);
	Object.assign(page, {
		params: { id: '3' },
		url: new URL('http://localhost/groups/3?part=care')
	});
});

const role = (name: string) =>
	screen.findByLabelText<HTMLSelectElement>(m.role_of({ name }), {}, { timeout: 3000 });
const setRole = async (name: string, value: Role) =>
	fireEvent.change(await role(name), { target: { value } });

it('asks who this person is only when their own role has changed', async () => {
	users = [person('me', 'keeper'), person('asha', 'keeper'), person('ravi', 'listener')];
	currentUser.set(me('keeper'));
	render(Collection);
	await setRole('ravi', 'contributor');
	await waitFor(async () => expect((await role('ravi')).disabled).toBe(false));
	expect((await role('ravi')).value).toBe('contributor');
	expect(askedWho).toBe(0);

	await setRole('me', 'listener');
	await waitFor(() => expect(screen.queryByLabelText(m.role_of({ name: 'ravi' }))).toBeNull());
	await waitFor(() => expect(screen.queryByText(m.choose_title())).toBeNull());
	expect(askedWho).toBe(1);
});

it('gives a person who joins the rights of a member', async () => {
	users = [person('asha', 'keeper')];
	currentUser.set(me());
	render(Collection);
	await fireEvent.click(await screen.findByRole('button', { name: m.collections_join() }));
	await waitFor(() => expect(askedWho).toBe(1));
});
