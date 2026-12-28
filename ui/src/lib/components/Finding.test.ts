import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/svelte';

const api = vi.hoisted(() => ({
	words: vi.fn(),
	setWords: vi.fn(),
	similar: vi.fn(),
	fromLink: vi.fn(),
	get: vi.fn()
}));
vi.mock('#lib/api.ts', () => ({ archive: api, linkProblem: (e: { code?: string }) => e.code }));
const job = vi.hoisted(() => ({ pollJob: vi.fn() }));
vi.mock('#lib/events.ts', () => job);

import type { SpokenLine } from '#lib/api.ts';
import * as m from '#lib/i18n/messages.js';
import { playbackPosition } from '#lib/stores.ts';
import AddFromLink from './AddFromLink.svelte';
import SimilarRecordings from './SimilarRecordings.svelte';
import WordsPanel from './WordsPanel.svelte';

const line = (start: number, text: string): SpokenLine => ({ start, end: start + 2, text });
const words = [line(0, 'We came'), line(2, 'The RIVER rose'), line(9, 'we ran')];

beforeEach(() => {
	vi.resetAllMocks();
	playbackPosition.set(0);
	api.words.mockResolvedValue({ data: words });
	api.setWords.mockResolvedValue({ data: words });
});

describe('WordsPanel', () => {
	const show = (canEdit: boolean, onseek = vi.fn()) => ({
		onseek,
		...render(WordsPanel, { uuid: 'u', canEdit, onseek })
	});

	it('takes a person to the second of a line, and marks what is said now', async () => {
		const { onseek } = show(false);
		await fireEvent.click(await screen.findByText('The RIVER rose'));
		expect(onseek).toHaveBeenCalledWith(2);
		playbackPosition.set(3);
		await waitFor(() =>
			expect(
				screen.getByText('The RIVER rose').closest('button')?.getAttribute('aria-current')
			).toBe('true')
		);
		playbackPosition.set(6); // silence
		await waitFor(() =>
			expect(
				screen.getByText('The RIVER rose').closest('button')?.getAttribute('aria-current')
			).toBeNull()
		);
	});

	it('finds a word in a long talk', async () => {
		api.words.mockResolvedValue({
			data: [...words, ...[20, 30, 40, 50].map((at) => line(at, `more ${at}`))]
		});
		show(false);
		await fireEvent.input(await screen.findByLabelText(m.words_find()), {
			target: { value: 'river' }
		});
		expect(screen.getByText('The RIVER rose')).toBeTruthy();
		expect(screen.queryByText('We came')).toBeNull();
	});

	it('shows nothing to a listener when there are no words', async () => {
		api.words.mockRejectedValue(new Error());
		const { container } = show(false);
		await Promise.resolve();
		expect(container.querySelector('details')).toBeNull();
	});

	it('a new line ends where the next one starts', async () => {
		show(true);
		await screen.findByText('We came');
		playbackPosition.set(6);
		await fireEvent.click(await screen.findByText(m.words_write({ time: '0:06' })));
		await fireEvent.input(screen.getByRole('textbox'), { target: { value: 'night' } });
		await fireEvent.click(screen.getByText(m.chapters_save()));
		expect(api.setWords).toHaveBeenCalledWith('u', [...words, { start: 6, end: 9, text: 'night' }]);
	});

	it('says what is wrong with a file', async () => {
		api.setWords.mockRejectedValue(new Error());
		show(true);
		const input = await screen.findByLabelText(m.words_file(), { exact: false });
		await fireEvent.change(input, { target: { files: [new File(['x'], 'a.vtt')] } });
		expect((await screen.findByRole('alert')).textContent).toBe(m.words_file_bad());
	});
});

describe('SimilarRecordings', () => {
	it('is silent when there are none or the server is away', async () => {
		api.similar.mockRejectedValue(new Error());
		const { container } = render(SimilarRecordings, { uuid: 'u' });
		await new Promise((r) => setTimeout(r));
		expect(container.textContent).toBe('');
	});
});

describe('AddFromLink', () => {
	async function add(onadded = vi.fn()) {
		render(AddFromLink, { groupId: 4, name: 'Song', onadded });
		await fireEvent.input(screen.getByLabelText(m.link_label()), {
			target: { value: ' https://a.org/b.mp3 ' }
		});
		await fireEvent.click(screen.getByText(m.link_go()));
		return onadded;
	}

	it('gives the recording when the server has it', async () => {
		api.fromLink.mockResolvedValue({ data: { job_id: 'j', uuid: 'new' } });
		api.get.mockResolvedValue({ data: { uuid: 'new' } });
		job.pollJob.mockImplementation(
			(_: string, say: (s: string) => void) => (say('complete'), { stop: vi.fn() })
		);
		const onadded = await add();
		expect(api.fromLink).toHaveBeenCalledWith('https://a.org/b.mp3', 4, 'Song');
		await waitFor(() => expect(onadded).toHaveBeenCalledWith({ uuid: 'new' }));
	});

	it('says why a link cannot be used, and lets the person try another', async () => {
		api.fromLink.mockRejectedValue({ code: 'no_recording' });
		const onadded = await add();
		expect((await screen.findByRole('alert')).textContent).toBe(m.link_no_recording());
		expect(screen.getByText<HTMLButtonElement>(m.link_go()).disabled).toBe(false);
		expect(onadded).not.toHaveBeenCalled();
	});
});
