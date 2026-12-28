import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/svelte';

const guests = vi.hoisted(() => ({ link: vi.fn(), makeLink: vi.fn(), stopLink: vi.fn() }));
vi.mock('#lib/api.ts', () => ({ guests }));

import * as m from '#lib/i18n/messages.js';
import GuestLink from './GuestLink.svelte';

const answer = (chats: object) => ({
	data: { link: { token: 'abc', left: 30, expires_at: '2027-01-02T00:00:00Z', chats } }
});
const open = () => render(GuestLink, { groupId: 1, name: 'Voices' });

describe('the link for guests', () => {
	beforeEach(() => vi.resetAllMocks());

	it('also shows the link for each chat that is connected', async () => {
		guests.link.mockResolvedValue({ data: { link: null } });
		guests.makeLink.mockResolvedValue(answer({ telegram: 'https://t.me/bot?start=abc' }));
		open();
		await fireEvent.click(await screen.findByRole('button', { name: m.guest_many() }));
		expect(await screen.findByText(m.guest_chats())).toBeInTheDocument();
		expect(screen.getByLabelText(m.guest_chat_link({ service: 'Telegram' }))).toHaveValue(
			'https://t.me/bot?start=abc'
		);
		expect(screen.queryByLabelText(/WhatsApp/)).not.toBeInTheDocument();
	});

	it('says nothing about chats when none is connected', async () => {
		guests.link.mockResolvedValue(answer({}));
		open();
		await screen.findByText(m.guest_left({ count: '30' }));
		expect(screen.queryByText(m.guest_chats())).not.toBeInTheDocument();
	});

	it('says when the link could not be read', async () => {
		guests.link.mockRejectedValue(new Error());
		open();
		expect(await screen.findByRole('alert')).toBeInTheDocument();
	});
});
