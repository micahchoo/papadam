import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/svelte';

const mocks = vi.hoisted(() => ({ sendRecording: vi.fn(), allRecordings: vi.fn() }));
vi.mock('#lib/send-recording.ts', () => ({ sendRecording: mocks.sendRecording }));
vi.mock('#lib/keep.ts', () => ({ allRecordings: mocks.allRecordings }));
vi.mock('#lib/stores.ts', async () => ({
	groupMediaList: (await import('svelte/store')).writable([])
}));

import * as m from '#lib/i18n/messages.js';
import { WaitsInOutbox } from '#lib/outbox.ts';
import ManyUploads from './ManyUploads.svelte';

const file = (name: string, size = 3) => new File(['x'.repeat(size)], name, { type: 'audio/mpeg' });
const show = (files: File[]) =>
	render(ManyUploads, { files, groupId: 1, form: () => new FormData(), onclose: vi.fn() });
const sent = () => mocks.sendRecording.mock.calls.map((call) => (call[0] as File).name);

beforeEach(() => {
	vi.resetAllMocks();
	mocks.allRecordings.mockResolvedValue([]);
	mocks.sendRecording.mockResolvedValue({ uuid: 'x' });
});

describe('ManyUploads', () => {
	it('does not send again what the collection has, so a stopped folder goes on', async () => {
		mocks.allRecordings.mockResolvedValue([
			{ orig_name: 'a.mp3', orig_size: 3 },
			{ orig_name: 'b.mp3', orig_size: 99 }
		]);
		show([file('a.mp3'), file('b.mp3')]);
		await screen.findByText(m.many_progress({ done: '2', count: '2' }));
		expect(sent()).toEqual(['b.mp3']);
		expect(screen.getByText(new RegExp(m.many_already()))).toBeInTheDocument();
	});

	it('goes on after one that fails, and tries only that one again', async () => {
		mocks.sendRecording.mockRejectedValueOnce(new Error('refused'));
		show([file('a.mp3'), file('b.mp3')]);
		await screen.findByText(m.many_failed());
		await fireEvent.click(await screen.findByText(m.activity_again()));
		await screen.findByText(m.many_progress({ done: '2', count: '2' }));
		expect(sent()).toEqual(['a.mp3', 'b.mp3', 'a.mp3']);
	});

	it('sends one after the other and stops when the window closes', async () => {
		let arrive = (_: unknown): void => undefined;
		mocks.sendRecording.mockReturnValueOnce(new Promise((resolve) => (arrive = resolve)));
		const { unmount } = show([file('a.mp3'), file('b.mp3')]);
		await screen.findByText(m.upload_sending());
		expect(sent()).toEqual(['a.mp3']);
		unmount();
		arrive({ uuid: 'x' });
		await new Promise((resolve) => setTimeout(resolve, 10));
		expect(sent()).toEqual(['a.mp3']);
	});

	it('does not call it lost when it waits on this device', async () => {
		mocks.allRecordings.mockRejectedValue(new Error('offline'));
		mocks.sendRecording.mockRejectedValue(new WaitsInOutbox());
		show([file('a.mp3')]);
		expect(await screen.findByText(m.many_kept())).toBeInTheDocument();
		expect(screen.queryByText(m.activity_again())).toBeNull();
	});
});
