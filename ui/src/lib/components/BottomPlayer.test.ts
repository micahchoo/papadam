import { get as read } from 'svelte/store';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/svelte';
import * as m from '$lib/i18n/messages';

const { get, attachHls } = vi.hoisted(() => ({ get: vi.fn(), attachHls: vi.fn() }));
vi.mock('$app/paths', () => ({ base: '' }));
vi.mock('$lib/api', () => ({ archive: { get } }));
vi.mock('$lib/hls', () => ({ attachHls }));
vi.mock('$lib/keep', () => ({ canKeep: () => false, keptFile: vi.fn() }));
import { closeQueue, playInRow, queue, step } from '$lib/queue';
import BottomPlayer from './BottomPlayer.svelte';

const tracks = ['a', 'b'].map((uuid) => ({ uuid, name: `Song ${uuid}`, group: 1 }));
const file = (uuid: string) => ({
	data: { upload: `/${uuid}.mp3`, stream_url: `/${uuid}/main.m3u8` }
});

beforeEach(() => {
	vi.clearAllMocks();
	closeQueue();
	HTMLMediaElement.prototype.play = vi.fn().mockResolvedValue(undefined);
	HTMLMediaElement.prototype.pause = vi.fn();
	get.mockImplementation((uuid: string) => Promise.resolve(file(uuid)));
	attachHls.mockReturnValue({ hls: null, destroy: vi.fn() });
});

const addresses = (): unknown[] => attachHls.mock.calls.map((c) => c[1] as unknown);

describe('the player at the bottom', () => {
	it('is not there when nothing was chosen', () => {
		render(BottomPlayer);
		expect(screen.queryByRole('region')).toBeNull();
	});

	it('goes to the next recording at the end, and away after the last', async () => {
		playInRow(tracks);
		const { container } = render(BottomPlayer);
		await waitFor(() => expect(addresses()).toEqual(['/a/main.m3u8']));
		const player = (): Element => container.querySelector('audio') as Element;
		await fireEvent(player(), new Event('ended'));
		await waitFor(() => expect(addresses()).toEqual(['/a/main.m3u8', '/b/main.m3u8']));
		expect(screen.getByRole('link')).toHaveTextContent('Song b');
		await fireEvent(player(), new Event('ended'));
		expect(screen.queryByRole('region')).toBeNull();
	});

	it('plays the original when the stream fails, and speaks up when that fails too', async () => {
		attachHls.mockImplementation((_el, _url, _level, failed: () => void) => {
			queueMicrotask(failed);
			return { hls: null, destroy: vi.fn() };
		});
		playInRow(tracks.slice(0, 1));
		render(BottomPlayer);
		expect(await screen.findByRole('alert')).toHaveTextContent(m.queue_failed());
		expect(addresses()).toEqual(['/a/main.m3u8', '/a.mp3']);
	});

	it('does not play the answer of a recording that was skipped meanwhile', async () => {
		let late: (value: unknown) => void = () => undefined;
		get.mockImplementationOnce(() => new Promise((ok) => (late = ok)));
		playInRow(tracks);
		render(BottomPlayer);
		await waitFor(() => expect(get).toHaveBeenCalledWith('a'));
		step(1);
		await waitFor(() => expect(addresses()).toEqual(['/b/main.m3u8']));
		late(file('a'));
		await Promise.resolve();
		expect(addresses()).toEqual(['/b/main.m3u8']);
	});
});

describe('the queue', () => {
	it('stays at the first one when a person goes back too far', () => {
		playInRow(tracks);
		step(-1);
		expect(read(queue)?.at).toBe(0);
	});

	it('is nothing when there is nothing to play', () => {
		playInRow([]);
		expect(read(queue)).toBeNull();
	});
});
