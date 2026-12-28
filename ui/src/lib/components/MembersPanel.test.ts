/** Members of a collection: find, add, remove, leave. */

import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/svelte';

const { addUser, removeUser, setRole, search } = vi.hoisted(() => ({
	setRole: vi.fn(),
	addUser: vi.fn(),
	removeUser: vi.fn(),
	search: vi.fn()
}));
vi.mock('#lib/api.ts', () => ({ groups: { addUser, removeUser, setRole }, users: { search } }));

import type { Group, Member } from '#lib/api.ts';
import MembersPanel from './MembersPanel.svelte';

const person = (id: string): Member => ({
	id,
	username: id,
	first_name: '',
	last_name: '',
	role: id === 'me' ? 'keeper' : 'contributor'
});
const group = (...ids: string[]) => ({ id: 7, users: ids.map(person) }) as unknown as Group;

function open(g: Group, canManage = true) {
	const onchange = vi.fn();
	const onleave = vi.fn();
	render(MembersPanel, { group: g, meId: 'me', canManage, onchange, onleave });
	return { onchange, onleave };
}

async function lookFor(text: string) {
	await fireEvent.click(screen.getByText('Add a person'));
	await fireEvent.input(screen.getByRole('searchbox'), { target: { value: text } });
}

describe('MembersPanel', () => {
	beforeEach(() => vi.resetAllMocks());

	it('adds a person who was found by name', async () => {
		search.mockResolvedValue({ data: { results: [person('asha')] } });
		const after = group('me', 'asha');
		addUser.mockResolvedValue({ data: after });
		const { onchange } = open(group('me'));
		await lookFor('ash');
		await fireEvent.click(await screen.findByRole('button', { name: 'Add' }));
		expect(addUser).toHaveBeenCalledWith(7, 'asha');
		await waitFor(() => expect(onchange).toHaveBeenCalledWith(after));
	});

	it('does not offer to add a person twice', async () => {
		search.mockResolvedValue({ data: { results: [person('ravi')] } });
		open(group('me', 'ravi'));
		await lookFor('rav');
		expect(await screen.findByText('Already a member')).toBeInTheDocument();
		expect(screen.queryByRole('button', { name: 'Add' })).toBeNull();
	});

	it('removes nobody before the second tap', async () => {
		removeUser.mockResolvedValue({ data: group('me') });
		const { onleave } = open(group('me', 'ravi'));
		await fireEvent.click(screen.getByText('Remove'));
		expect(removeUser).not.toHaveBeenCalled();
		await fireEvent.click(screen.getByText('Remove ravi?'));
		expect(removeUser).toHaveBeenCalledWith(7, 'ravi');
		expect(onleave).not.toHaveBeenCalled();
	});

	it('tells the only keeper why they cannot leave', () => {
		open(group('me', 'ravi'));
		expect(screen.getByText(/only keeper/)).toBeInTheDocument();
		expect(screen.queryByText('Leave this collection')).toBeNull();
	});

	it('shows a contributor the people but no way to change them', () => {
		const g = group('ravi', 'asha');
		g.users.push({ ...person('me'), role: 'contributor' });
		open(g, false);
		expect(screen.getByText('asha')).toBeInTheDocument();
		expect(screen.queryByRole('combobox')).toBeNull();
		expect(screen.queryByText('Remove')).toBeNull();
		expect(screen.queryByText('Add a person')).toBeNull();
		expect(screen.getByText('Leave this collection')).toBeInTheDocument();
	});

	it('puts the old role back when the change fails', async () => {
		setRole.mockRejectedValue(new Error('offline'));
		open(group('me', 'ravi'));
		const select = screen.getByLabelText<HTMLSelectElement>('Role of ravi');
		await fireEvent.change(select, { target: { value: 'keeper' } });
		expect(setRole).toHaveBeenCalledWith(7, 'ravi', 'keeper');
		expect(await screen.findByRole('alert')).toBeInTheDocument();
		expect(select.value).toBe('contributor');
	});

	it('stays put and says so when leaving fails', async () => {
		removeUser.mockRejectedValue(new Error('offline'));
		const g = group('ravi');
		g.users.push({ ...person('me'), role: 'listener' });
		const { onleave } = open(g, false);
		await fireEvent.click(screen.getByText('Leave this collection'));
		await fireEvent.click(screen.getByRole('button', { name: 'Leave this collection' }));
		expect(await screen.findByRole('alert')).toBeInTheDocument();
		expect(onleave).not.toHaveBeenCalled();
	});
});
