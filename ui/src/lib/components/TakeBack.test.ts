import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/svelte';
import type { TakeBackRequest } from '$lib/api';
import * as m from '$lib/i18n/messages';

const { ask, answer } = vi.hoisted(() => ({ ask: vi.fn(), answer: vi.fn() }));
vi.mock('$app/paths', () => ({ base: '' }));
vi.mock('$lib/api', () => ({ takeBack: { ask, answer } }));
import TakeBackAnswer from './TakeBackAnswer.svelte';
import TakeBackAsk from './TakeBackAsk.svelte';

beforeEach(() => {
	vi.clearAllMocks();
	localStorage.clear();
});

describe('a speaker asks', () => {
	const send = async (): Promise<void> => {
		await fireEvent.input(screen.getByLabelText(m.take_back_who()), { target: { value: 'Asha' } });
		await fireEvent.click(screen.getByRole('button', { name: m.take_back_ask() }));
	};

	it('gets a link to the answer, also after the page was closed', async () => {
		ask.mockResolvedValue({ data: { uuid: 'secret' } });
		const { unmount } = render(TakeBackAsk, {
			props: { uuid: 'song', kind: 'take_back' as const }
		});
		await send();
		expect(ask).toHaveBeenCalledWith('song', 'take_back', 'Asha', '');
		expect(await screen.findByRole('link')).toHaveAttribute(
			'href',
			expect.stringContaining('/take-back/secret')
		);
		unmount();
		render(TakeBackAsk, { props: { uuid: 'song', kind: 'take_back' as const } });
		expect(screen.getByRole('link')).toHaveAttribute(
			'href',
			expect.stringContaining('/take-back/secret')
		);
	});

	it('keeps the words when the network fails', async () => {
		ask.mockRejectedValue(new Error('offline'));
		render(TakeBackAsk, { props: { uuid: 'song', kind: 'take_back' as const } });
		await send();
		expect(await screen.findByRole('alert')).toBeInTheDocument();
		expect(screen.getByLabelText(m.take_back_who())).toHaveValue('Asha');
	});
});

describe('a listener reports a problem', () => {
	it('needs words, but no name', async () => {
		ask.mockResolvedValue({ data: { uuid: 'secret' } });
		render(TakeBackAsk, { props: { uuid: 'song', kind: 'problem' as const } });
		const send = screen.getByRole('button', { name: m.take_back_ask() });
		expect(send).toBeDisabled();
		await fireEvent.input(screen.getByLabelText(m.problem_what()), {
			target: { value: 'Not true' }
		});
		await fireEvent.click(send);
		expect(ask).toHaveBeenCalledWith('song', 'problem', '', 'Not true');
	});
});

describe('a keeper answers', () => {
	const request = {
		uuid: 'r',
		kind: 'take_back',
		recording_name: 'My song',
		who: 'Asha',
		reason: '',
		recording: 'song',
		group: 1
	} as TakeBackRequest;

	it('cannot keep it without a reason', async () => {
		const ondone = vi.fn();
		render(TakeBackAnswer, { props: { request, ondone } });
		await fireEvent.click(screen.getByRole('button', { name: m.take_back_keep() }));
		expect(screen.getByRole('alert')).toHaveTextContent(m.take_back_say_why());
		expect(answer).not.toHaveBeenCalled();
		expect(ondone).not.toHaveBeenCalled();
	});

	it('takes it away', async () => {
		const ondone = vi.fn();
		answer.mockResolvedValue({ data: {} });
		render(TakeBackAnswer, { props: { request, ondone } });
		await fireEvent.click(screen.getByRole('button', { name: m.take_back_remove() }));
		expect(answer).toHaveBeenCalledWith('r', 'removed', '');
		await vi.waitFor(() => expect(ondone).toHaveBeenCalled());
	});
});
