import { beforeEach, describe, expect, it, vi } from 'vitest';
import { render, screen, within } from '@testing-library/svelte';
import axios, { AxiosError } from 'axios';
import type { InternalAxiosRequestConfig } from 'axios';
import { get } from 'svelte/store';
import { page } from '$app/state';
import * as m from '#lib/i18n/messages.js';
import { queue } from '#lib/queue.ts';

const RECORDING = '/api/v1/archive/r1/';
const NOTES = '/api/v1/annotate/search/r1/';
const LINKS = '/api/v1/media-relation/media-refs/r1/';

type Answer = (status: number, data?: unknown) => void;
/** The server answers only when the test says so */
let waiting: Map<string, Answer>;
axios.defaults.adapter = (config: InternalAxiosRequestConfig) =>
	new Promise((ok, no) => {
		waiting.set(config.url ?? '', (status, data) => {
			const response = { data, status, statusText: '', headers: {}, config };
			if (status < 400) ok(response);
			else no(new AxiosError('refused', String(status), config, null, response));
		});
	});
vi.stubGlobal('fetch', () => Promise.resolve(new Response('{}')));

// Only now: api.ts takes the server from above when it loads
const { default: Recording } = await import('./+page.svelte');

const recording = {
	uuid: 'r1',
	name: 'The flood',
	description: '',
	tags: [],
	group: { id: 3, name: 'Voices', is_public: true },
	is_public: true,
	upload: null,
	file_extension: 'audio/mpeg',
	created_at: '2026-01-01T00:00:00Z'
};
const note = {
	id: 1,
	uuid: 'n1',
	media_reference_id: 'r1',
	media_target: 't=1,2',
	annotation_text: 'My mother told this too',
	annotation_type: 'text',
	reply_to: null,
	tags: [],
	created_at: '2026-01-01T00:00:00Z'
};
const answer = (url: string, status: number, data?: unknown) => waiting.get(url)?.(status, data);
const title = () => screen.findByRole('heading', { name: recording.name });

function open(part = 'notes') {
	Object.assign(page, {
		params: { id: '3', slug: 'r1' },
		url: new URL(`http://localhost/groups/3/media/r1?part=${part}`)
	});
	return render(Recording);
}
const allAsked = () =>
	vi.waitFor(() => expect([...waiting.keys()].sort()).toEqual([LINKS, NOTES, RECORDING].sort()));

beforeEach(() => {
	waiting = new Map();
});

describe('the page of a recording', () => {
	it('asks for the notes and the links without waiting for the recording', async () => {
		open();
		await allAsked();
	});

	it('shows the recording while the notes and the links still wait', async () => {
		open();
		await allAsked();
		answer(RECORDING, 200, recording);
		expect(await title()).toBeInTheDocument();
	});

	it('keeps notes that come before the recording', async () => {
		open();
		await allAsked();
		answer(NOTES, 200, [note]);
		answer(LINKS, 200, []);
		await new Promise((r) => setTimeout(r));
		answer(RECORDING, 200, recording);
		expect(await screen.findByText(note.annotation_text)).toBeInTheDocument();
	});

	it('keeps links that come before the recording', async () => {
		open('about');
		await allAsked();
		answer(LINKS, 200, [{ ...note, annotation_text: 'See the other flood' }]);
		await new Promise((r) => setTimeout(r));
		answer(RECORDING, 200, recording);
		expect(await screen.findByText('See the other flood')).toBeInTheDocument();
	});

	it('says one thing when the person may not see any of it', async () => {
		open();
		await allAsked();
		for (const url of [NOTES, LINKS, RECORDING]) answer(url, 403);
		expect(await screen.findByRole('alert')).toHaveTextContent(m.recording_failed());
		expect(screen.queryByText(m.notes_failed())).not.toBeInTheDocument();
	});

	it('shows the recording, and says that the notes failed', async () => {
		open();
		await allAsked();
		answer(NOTES, 500);
		answer(LINKS, 500);
		answer(RECORDING, 200, recording);
		expect(await title()).toBeInTheDocument();
		expect(await screen.findByText(m.notes_failed())).toBeInTheDocument();
	});

	it('gives the player at the bottom what it has, when the person leaves while it plays', async () => {
		const file = { upload: '/files/r1.mp3', stream_url: '' };
		const { unmount, container } = open();
		await allAsked();
		answer(RECORDING, 200, { ...recording, ...file });
		await title();
		const player = container.querySelector('audio') as HTMLAudioElement;
		vi.spyOn(player, 'paused', 'get').mockReturnValue(false);
		player.currentTime = 7;
		unmount();
		expect(get(queue)).toMatchObject({ tracks: [{ uuid: 'r1', file }], from: 7 });
	});

	it('stays quiet when the person leaves before the answers', async () => {
		const { unmount } = open();
		await allAsked();
		unmount();
		answer(NOTES, 200, [note]);
		answer(LINKS, 403);
		answer(RECORDING, 200, recording);
		await new Promise((r) => setTimeout(r));
		expect(screen.queryByText(recording.name)).not.toBeInTheDocument();
	});

	it('shows each reply under its note, in both lists, without asking for more', async () => {
		const voice = { annotation_type: 'audio', annotation_audio: '/files/v.mp3' };
		const notes = [
			{ ...note, id: 1, annotation_text: 'A story' },
			{ ...note, id: 2, annotation_text: 'The same slowly', ...voice, said_again: 'slow' },
			{ ...note, id: 3, annotation_text: 'In Tamil', ...voice, said_again: 'translation' },
			{ ...note, id: 4, annotation_text: 'Under the story', reply_to: 1 },
			{ ...note, id: 5, annotation_text: 'Under the slow voice', reply_to: 2 },
			{ ...note, id: 6, annotation_text: 'Under Tamil', reply_to: 3 },
			{ ...note, id: 7, annotation_text: 'Under that reply', reply_to: 6 },
			{ ...note, id: 8, annotation_text: 'Said again', reply_to: 1, ...voice, said_again: 'slow' }
		].map((n) => ({ ...n, uuid: `n${n.id}` }));
		open();
		await allAsked();
		answer(NOTES, 200, notes);
		answer(LINKS, 200, []);
		answer(RECORDING, 200, recording);
		await title();
		/** What stands in the thread of this note, except the note itself */
		const under = (text: string): string[] => {
			const thread = within(screen.getByText(text).closest('li') as HTMLElement);
			return notes
				.map((n) => n.annotation_text)
				.filter((other) => other !== text && thread.queryByText(other));
		};
		expect(under('A story')).toEqual(['Under the story', 'Said again']);
		expect(under('The same slowly')).toEqual(['Under the slow voice']);
		expect(under('In Tamil')).toEqual(['Under Tamil', 'Under that reply']);
		await allAsked();
	});

	it('has nothing to press under a note without replies when the person may not add', async () => {
		open();
		await allAsked();
		answer(NOTES, 200, [note]);
		answer(RECORDING, 200, recording);
		const thread = (await screen.findByText(note.annotation_text)).closest('li') as HTMLElement;
		expect(within(thread).queryByRole('button', { name: /repl/i })).toBeNull();
	});
});
