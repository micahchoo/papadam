import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/svelte';
import { tick } from 'svelte';
import axios, { AxiosError } from 'axios';
import type { InternalAxiosRequestConfig } from 'axios';
import { page } from '$app/state';
import * as m from '#lib/i18n/messages.js';

type Answer = (recordings: object[] | null, date?: string) => void;
/** Requests for the list that have no answer yet: the server answers when the test says so */
let waiting: Answer[] = [];
axios.defaults.adapter = (config: InternalAxiosRequestConfig) =>
	new Promise((ok, no) => {
		waiting.push((recordings, date) => {
			const data = { count: 0, next: null, previous: null, results: recordings };
			const headers = date ? { date } : {};
			const response = { data, status: 200, statusText: '', headers, config };
			if (recordings) ok(response);
			else no(new AxiosError('no network', 'ERR_NETWORK', config));
		});
	});
vi.stubGlobal('fetch', () => Promise.resolve(new Response('{}')));

// Only now: api.ts takes the server from above when it loads
const { default: Screen } = await import('./+page.svelte');

/** The server signs a link anew in each answer */
const recording = (uuid: string, signed = 'first', type = 'audio/mpeg') => ({
	uuid,
	name: `Song ${uuid}`,
	speaker: '',
	group: { id: 3, name: 'Voices', is_public: true },
	is_public: true,
	upload: `/files/${signed}/${uuid}`,
	stream_url: '',
	file_extension: type,
	cover: null
});

const HOUR = 60 * 60 * 1000;
const PAUSE = 2_000;
const player = (): HTMLMediaElement | null => document.querySelector('audio, video');
const plays = (): string | null | undefined => player()?.getAttribute('src');
const shows = (uuid: string): void => {
	expect(screen.getByText(`Song ${uuid}`)).toBeInTheDocument();
	expect(screen.getByLabelText(m.labels_code({ name: `Song ${uuid}` }))).toBeInTheDocument();
};

async function answer(...with_: Parameters<Answer>): Promise<void> {
	await vi.waitFor(() => expect(waiting).toHaveLength(1));
	waiting.shift()?.(...with_);
	await vi.advanceTimersByTimeAsync(0);
	await tick();
}
async function ends(after = 0): Promise<void> {
	vi.setSystemTime(Date.now() + after);
	await fireEvent(player() as Element, new Event('ended'));
	await vi.advanceTimersByTimeAsync(PAUSE);
	await tick();
}
async function start(list: object[], date?: string): Promise<void> {
	render(Screen);
	await answer(list, date);
	await fireEvent.click(screen.getByRole('button', { name: new RegExp(m.screen_start()) }));
}

beforeEach(() => {
	vi.useFakeTimers();
	waiting = [];
	Object.assign(page, { params: { id: '3' }, url: new URL('http://localhost/groups/3/screen') });
	HTMLMediaElement.prototype.play = vi.fn().mockResolvedValue(undefined);
});
afterEach(() => vi.useRealTimers());

describe('the event screen, when the links to the files get old', () => {
	it('asks for new links at the change of a turn, and only when the last ones are old', async () => {
		await start([recording('a'), recording('b')]);
		await ends();
		expect(waiting).toHaveLength(0);
		await ends(HOUR);
		// The next one does not wait for the answer
		expect(plays()).toBe('/files/first/a');
		await answer([recording('a', 'second'), recording('b', 'second')]);
		await ends();
		expect(plays()).toBe('/files/second/b');
		expect(waiting).toHaveLength(0);
	});

	it.each([
		['the same list', ['a', 'b']],
		['a list with one more in front', ['new', 'a', 'b']],
		['a list without what plays now', ['a']],
		['an empty list', []]
	])('goes on with what plays now when %s arrives', async (_what, uuids) => {
		await start([recording('a'), recording('b')]);
		await ends(HOUR);
		const before = player();
		await answer(uuids.map((uuid) => recording(uuid, 'second')));
		expect(player()).toBe(before);
		expect(plays()).toBe('/files/first/b');
		shows('b');
	});

	it('does not turn the sound that plays into a video that was added', async () => {
		await start([recording('a'), recording('b')]);
		await ends(HOUR);
		const before = player();
		await answer(['v', 'w', 'x', 'y'].map((v) => recording(v, 'second', 'video/mp4')));
		expect(player()).toBe(before);
		await ends();
		expect(player()?.tagName).toBe('VIDEO');
	});

	it.each([
		['the server is away', null],
		['nothing is left to show', []]
	])('keeps the old list when %s, and asks again at the next turn', async (_what, given) => {
		await start([recording('a'), recording('b')]);
		await ends(HOUR);
		await answer(given);
		await ends();
		shows('a');
		await answer([recording('a', 'second'), recording('b', 'second')]);
		await ends();
		expect(plays()).toBe('/files/second/b');
	});

	it('does not take the saved answer of the service worker for a new one', async () => {
		const [old, now] = ['Mon, 28 Dec 2026 10:00:00 GMT', 'Mon, 28 Dec 2026 11:00:00 GMT'];
		await start([recording('a')], old);
		await ends(HOUR);
		await answer([recording('a')], old);
		await ends();
		await answer([recording('a', 'second')], now);
		await ends();
		expect(plays()).toBe('/files/second/a');
	});

	it('does not ask twice at the same time', async () => {
		await start([recording('a'), recording('b')]);
		await ends(HOUR);
		await ends();
		expect(waiting).toHaveLength(1);
	});

	it('plays one recording alone again and again, with the new link', async () => {
		await start([recording('a')]);
		const first = player();
		await ends(HOUR);
		expect(player()).not.toBe(first);
		await answer([recording('a', 'second')]);
		expect(plays()).toBe('/files/first/a');
		await ends();
		expect(plays()).toBe('/files/second/a');
	});
});
