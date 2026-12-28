import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/svelte';

const asks = vi.hoisted(() => ({ state: vi.fn(), ask: vi.fn(), answer: vi.fn() }));
const groups = vi.hoisted(() => ({ activity: vi.fn() }));
const guests = vi.hoisted(() => ({ open: vi.fn(), send: vi.fn(), undo: vi.fn() }));
vi.mock('$lib/api', () => ({
	asks,
	groups,
	guests,
	isAxiosError: (e: unknown) => typeof e === 'object' && e !== null && 'response' in e,
	clearSession: vi.fn()
}));
vi.mock('$app/paths', () => ({ base: '' }));
vi.mock('$app/stores', async () => ({
	page: (await import('svelte/store')).readable({ params: { token: 'tok' } })
}));
vi.mock('$lib/stores', async () => ({ dateLocale: (await import('svelte/store')).readable('en') }));

import * as m from '$lib/i18n/messages';
import GuestPage from '../../routes/guest/[token]/+page.svelte';
import ActivityList from './ActivityList.svelte';
import AskAnswer from './AskAnswer.svelte';
import AskToJoin from './AskToJoin.svelte';

const data = <T>(d: T) => Promise.resolve({ data: d });
const gone = { response: { status: 404 } };

beforeEach(() => {
	vi.resetAllMocks();
	URL.createObjectURL = () => 'blob:heard';
	URL.revokeObjectURL = () => undefined;
});

describe('asking for a place', () => {
	it('says what happens next, and does not offer to ask twice', async () => {
		asks.state.mockReturnValue(data({ state: '' }));
		asks.ask.mockReturnValue(data({ state: 'waiting' }));
		render(AskToJoin, { groupId: 3 });
		await fireEvent.input(await screen.findByRole('textbox'), { target: { value: ' I am Ravi ' } });
		await fireEvent.click(screen.getByText(m.ask_button()));
		expect(asks.ask).toHaveBeenCalledWith(3, 'I am Ravi');
		expect(await screen.findByText(m.ask_waiting())).toBeInTheDocument();
		expect(screen.queryByRole('button')).toBeNull();
	});

	it('tells a no', async () => {
		asks.state.mockReturnValue(data({ state: 'no' }));
		render(AskToJoin, { groupId: 3 });
		expect(await screen.findByText(m.ask_no())).toBeInTheDocument();
	});

	it('keeps the request on the screen of the keeper when the answer did not arrive', async () => {
		asks.answer.mockRejectedValueOnce(new Error('offline')).mockReturnValueOnce(data(null));
		const ondone = vi.fn();
		render(AskAnswer, {
			request: {
				id: 7,
				who: 'ravi',
				full_name: '',
				hello: null,
				words: '',
				group: 3,
				group_name: 'Songs',
				created_at: ''
			},
			ondone
		});
		await fireEvent.click(screen.getByText(m.ask_yes_listen()));
		expect(await screen.findByRole('alert')).toBeInTheDocument();
		expect(ondone).not.toHaveBeenCalled();
		await fireEvent.click(screen.getByText(m.ask_yes_listen()));
		await vi.waitFor(() => expect(ondone).toHaveBeenCalledOnce());
		expect(asks.answer).toHaveBeenLastCalledWith(7, 'listener');
	});
});

describe('who did what', () => {
	const row = (id: number, more: object = {}) => ({
		id,
		who: 'ravi',
		did: 'added',
		kind: 'recording',
		name: `song ${id}`,
		recording: 'u',
		at: '2026-12-27T10:00:00Z',
		...more
	});

	it('goes on from the oldest one it has, and links nothing that is gone', async () => {
		groups.activity
			.mockReturnValueOnce(
				data({ items: [row(9, { did: 'removed' }), row(8, { who: '' })], more: true })
			)
			.mockReturnValueOnce(data({ items: [row(7)], more: false }));
		const { container } = render(ActivityList, { groupId: 3 });
		const details = container.querySelector('details') as HTMLDetailsElement;
		details.open = true;
		await fireEvent(details, new Event('toggle'));
		await fireEvent.click(await screen.findByText(m.search_more()));
		expect(groups.activity).toHaveBeenLastCalledWith(3, 8);
		await screen.findByText('song 7');
		expect(screen.getAllByRole('link').map((a) => a.textContent)).toEqual(['song 8', 'song 7']);
		expect(screen.getByText(m.did_guest())).toBeInTheDocument();
	});
});

describe('the page of a guest', () => {
	const choose = async () => {
		const input = await vi.waitFor(
			() => document.querySelector('input[type=file]') as HTMLInputElement
		);
		await fireEvent.change(input, {
			target: { files: [new File(['x'], 'story.webm', { type: 'audio/webm' })] }
		});
	};
	const send = async () => {
		await fireEvent.input(screen.getByLabelText(m.guest_who()), { target: { value: 'Devi' } });
		await fireEvent.click(screen.getByText(m.guest_send()));
	};

	it('keeps the recording when it was not sent, sends it again, and takes it back', async () => {
		guests.open.mockReturnValue(data({ group_name: 'Songs' }));
		guests.send
			.mockRejectedValueOnce(new Error('offline'))
			.mockReturnValueOnce(data({ undo: 'slip' }));
		guests.undo.mockReturnValue(data(null));
		render(GuestPage);
		await vi.waitFor(() =>
			expect(screen.getByRole('heading', { name: 'Songs' })).toBeInTheDocument()
		);
		await choose();
		await send();
		expect(await screen.findByText(m.guest_failed())).toBeInTheDocument();
		await send();
		expect(await screen.findByText(m.guest_thanks())).toBeInTheDocument();
		await fireEvent.click(screen.getByText(m.guest_undo()));
		expect(await screen.findByText(m.guest_undone())).toBeInTheDocument();
		expect(guests.undo).toHaveBeenCalledWith('slip');
	});

	it('leaves the person what they said when the link ended meanwhile', async () => {
		guests.open.mockReturnValue(data({ group_name: 'Songs' }));
		guests.send.mockRejectedValue(gone);
		render(GuestPage);
		await vi.waitFor(() =>
			expect(screen.getByRole('heading', { name: 'Songs' })).toBeInTheDocument()
		);
		await choose();
		await send();
		expect(await screen.findByText(m.guest_ended())).toBeInTheDocument();
		expect(document.querySelector('audio')).not.toBeNull();
	});

	it('says that an old link ended', async () => {
		guests.open.mockRejectedValue(gone);
		render(GuestPage);
		expect(await screen.findByText(m.guest_ended())).toBeInTheDocument();
	});
});
