import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/svelte';

const { syncs, jobDone } = vi.hoisted(() => ({
	syncs: {
		get: vi.fn(),
		makeCode: vi.fn(),
		stopCode: vi.fn(),
		connect: vi.fn(),
		now: vi.fn(),
		disconnect: vi.fn()
	},
	jobDone: vi.fn()
}));
vi.mock('#lib/api.ts', () => ({
	syncs,
	isAxiosError: (e: unknown) => typeof e === 'object' && e !== null && 'response' in e
}));
vi.mock('#lib/events.ts', () => ({ jobDone }));

import * as m from '#lib/i18n/messages.js';
import SyncPanel from './SyncPanel.svelte';

const empty = { code: '', door: null, partner: null };
const partner = {
	address: 'https://town.example',
	worked_at: null,
	tried_at: null,
	problem: '',
	received: 1,
	sent: 2,
	skipped: 0
};

async function open(first: object, onnew = vi.fn()) {
	syncs.get.mockResolvedValueOnce({ data: first });
	const { container } = render(SyncPanel, { groupId: 1, onnew });
	const details = container.querySelector('details');
	if (!details) throw new Error('no panel');
	details.open = true;
	await fireEvent(details, new Event('toggle'));
	await vi.waitFor(() => expect(screen.queryByText(m.activity_loading())).toBeNull());
	return onnew;
}
const enter = async (code: string) => {
	await fireEvent.input(screen.getByPlaceholderText('https://…'), { target: { value: code } });
	await fireEvent.click(screen.getByText(m.sync_connect()));
};

beforeEach(() => vi.resetAllMocks());

describe('SyncPanel', () => {
	it('shows a new code, and says that it is shown once', async () => {
		await open(empty);
		syncs.makeCode.mockResolvedValue({
			data: { ...empty, code: 'https://town.example/sync#abc', door: { used_at: null } }
		});
		await fireEvent.click(screen.getByText(m.sync_make()));
		expect(await screen.findByText(m.sync_code_note())).toBeInTheDocument();
		expect(screen.getByDisplayValue('https://town.example/sync#abc')).toBeInTheDocument();
	});

	it('exchanges now, shows the numbers, and loads what arrived', async () => {
		const onnew = await open({ ...empty, partner });
		syncs.now.mockResolvedValue({ data: { job_id: 'j1' } });
		syncs.get.mockResolvedValue({ data: { ...empty, partner: { ...partner, received: 4 } } });
		await fireEvent.click(screen.getByText(m.sync_now()));
		expect(
			await screen.findByText(m.sync_counts({ received: '4', sent: '2' }))
		).toBeInTheDocument();
		expect(jobDone).toHaveBeenCalledWith('j1', expect.anything());
		expect(onnew).toHaveBeenCalledOnce();
	});

	it.each([
		[{ status: 400, data: { code: ['wrong'] } }, m.sync_bad_code],
		[{ status: 422, data: { code: 'refused' } }, m.sync_refused],
		[{ status: 422, data: { code: 'not_public' } }, m.sync_not_public],
		[{ status: 500, data: 'broken' }, m.sound_failed],
		[undefined, m.sound_failed]
	])('says why a code does not work, and keeps it: %j', async (response, words) => {
		await open(empty);
		syncs.connect.mockRejectedValue({ response });
		await enter('something');
		expect(await screen.findByRole('alert')).toHaveTextContent(words());
		expect(screen.getByPlaceholderText('https://…')).toHaveValue('something');
	});

	it('says what stopped the last exchange, and what did not go through', async () => {
		await open({ ...empty, partner: { ...partner, problem: 'unreachable', skipped: 3 } });
		expect(screen.getByText(m.sync_unreachable())).toBeInTheDocument();
		expect(screen.getByText(m.sync_skipped({ count: '3' }))).toBeInTheDocument();
	});
});
