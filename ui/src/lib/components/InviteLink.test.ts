import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/svelte';

const groups = vi.hoisted(() => ({ invite: vi.fn(), makeInvite: vi.fn(), stopInvite: vi.fn() }));
vi.mock('$lib/api', () => ({ groups }));
vi.mock('$app/paths', () => ({ base: '' }));
vi.mock('$lib/stores', async () => ({ dateLocale: (await import('svelte/store')).readable('en') }));

import InviteLink from './InviteLink.svelte';

const invite = { token: 'tok-1', role: 'listener', expires_at: '2026-02-01T00:00:00Z' };
const answer = (i: unknown) => Promise.resolve({ data: { invite: i } });
const link = () => screen.queryByLabelText<HTMLInputElement>('Link');

beforeEach(() => {
	vi.resetAllMocks();
	groups.invite.mockReturnValue(answer(null));
});

describe('InviteLink', () => {
	it('makes no link before the person has said what it allows', async () => {
		render(InviteLink, { groupId: 4, name: 'Songs' });
		groups.makeInvite.mockReturnValue(answer(invite));
		await fireEvent.click(await screen.findByText('Only listen'));
		expect(groups.makeInvite).toHaveBeenCalledWith(4, 'listener');
		expect((await screen.findByLabelText<HTMLInputElement>('Link')).value).toBe(
			`${window.location.origin}/join/tok-1`
		);
		expect(screen.getByRole('img', { name: /Songs/ })).toBeInTheDocument();
	});

	it('shows the link that exists, and takes it away when it is stopped', async () => {
		groups.invite.mockReturnValue(answer(invite));
		groups.stopInvite.mockReturnValue(answer(null));
		render(InviteLink, { groupId: 4, name: 'Songs' });
		await fireEvent.click(await screen.findByText('Stop this link'));
		expect(await screen.findByText('Only listen')).toBeInTheDocument();
		expect(link()).toBeNull();
	});

	it('keeps the link on the screen when it could not be stopped', async () => {
		groups.invite.mockReturnValue(answer(invite));
		groups.stopInvite.mockRejectedValue(new Error('offline'));
		render(InviteLink, { groupId: 4, name: 'Songs' });
		await fireEvent.click(await screen.findByText('Stop this link'));
		expect(await screen.findByRole('alert')).toBeInTheDocument();
		expect(link()).not.toBeNull();
	});
});
