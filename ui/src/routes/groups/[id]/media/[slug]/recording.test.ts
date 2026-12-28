import { beforeEach, describe, expect, it, vi } from 'vitest';
import { render, screen } from '@testing-library/svelte';
import axios, { AxiosError } from 'axios';
import type { InternalAxiosRequestConfig } from 'axios';
import { page } from '$app/state';
import * as m from '#lib/i18n/messages.js';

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
});
