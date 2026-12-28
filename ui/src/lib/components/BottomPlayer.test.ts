import { get as read } from 'svelte/store';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/svelte';
import * as m from '#lib/i18n/messages.js';

const { get, attachHls, keptFile, canKeep } = vi.hoisted(() => ({
	get: vi.fn(),
	attachHls: vi.fn(),
	keptFile: vi.fn(),
	canKeep: vi.fn()
}));
vi.mock('#lib/api.ts', () => ({ archive: { get } }));
vi.mock('#lib/hls.ts', () => ({ attachHls }));
vi.mock('#lib/keep.ts', () => ({ keptFile }));
vi.mock('#lib/kept-lock.ts', () => ({ canKeep }));
import { closeQueue, playInRow, queue, step } from '#lib/queue.ts';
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
	attachHls.mockReturnValue({ destroy: vi.fn() });
	canKeep.mockReturnValue(false);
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
			return { destroy: vi.fn() };
		});
		playInRow(tracks.slice(0, 1));
		render(BottomPlayer);
		expect(await screen.findByRole('alert')).toHaveTextContent(m.queue_failed());
		expect(addresses()).toEqual(['/a/main.m3u8', '/a.mp3']);
	});

	it('says so when a file without a stream does not play', async () => {
		get.mockResolvedValue({ data: { upload: '/a.mp3', stream_url: '' } });
		playInRow(tracks.slice(0, 1));
		const { container } = render(BottomPlayer);
		await waitFor(() => expect(addresses()).toEqual(['/a.mp3']));
		await fireEvent(container.querySelector('audio') as Element, new Event('error'));
		expect(await screen.findByRole('alert')).toHaveTextContent(m.queue_failed());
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

describe('a recording whose page was left while it played', () => {
	const stream = { upload: '/old/a.mp3', stream_url: '/old/a/main.m3u8' };
	/** Not converted yet, or never */
	const plain = { upload: '/old/a.mp3', stream_url: '' };
	const leave = (file: typeof stream, from = 0): HTMLAudioElement => {
		playInRow([{ uuid: 'a', name: 'Song a', group: 1, file }], from);
		return render(BottomPlayer).container.querySelector('audio') as HTMLAudioElement;
	};
	const plays = (address: string): Promise<void> =>
		waitFor(() => expect(addresses().at(-1)).toBe(address));
	/** hls.js tells of a stream, and the element of a file */
	const fails = {
		stream: () => (attachHls.mock.lastCall?.[3] as () => void)(),
		file: (player: Element) => void player.dispatchEvent(new Event('error'))
	};

	it.each([
		['its stream', stream, stream.stream_url],
		['its file when it has no stream', plain, plain.upload]
	])('plays %s without asking the server again', async (_what, file, address) => {
		leave(file);
		await plays(address);
		expect(get).not.toHaveBeenCalled();
	});

	it.each([
		['stream', stream],
		['file', plain]
	] as const)('goes on at the same second when the old link of a %s fails', async (kind, file) => {
		const player = leave(file, 50);
		await waitFor(() => expect(addresses()).toHaveLength(1));
		await fireEvent(player, new Event('loadedmetadata'));
		expect(player.currentTime).toBe(50);
		player.currentTime = 70;
		fails[kind](player);
		await plays('/a/main.m3u8');
		player.currentTime = 0;
		await fireEvent(player, new Event('loadedmetadata'));
		expect(player.currentTime).toBe(70);
		expect(screen.queryByRole('alert')).toBeNull();
	});

	it('says so when the new links fail too', async () => {
		const player = leave(plain);
		await plays(plain.upload);
		fails.file(player);
		await plays('/a/main.m3u8');
		fails.stream();
		await plays('/a.mp3');
		expect(screen.queryByRole('alert')).toBeNull();
		fails.file(player);
		expect(await screen.findByRole('alert')).toHaveTextContent(m.queue_failed());
		expect(get).toHaveBeenCalledOnce();
	});

	it('says so when there is no network for new links', async () => {
		get.mockRejectedValue(new Error('offline'));
		const player = leave(plain);
		await plays(plain.upload);
		fails.file(player);
		expect(await screen.findByRole('alert')).toHaveTextContent(m.queue_failed());
	});

	it('asks once when the stream and the element tell of the same failure', async () => {
		const player = leave(stream);
		await plays(stream.stream_url);
		fails.stream();
		fails.file(player);
		await plays('/a/main.m3u8');
		expect(get).toHaveBeenCalledOnce();
		expect(addresses()).not.toContain('/a.mp3');
	});

	it('plays the copy on this device first', async () => {
		URL.revokeObjectURL = vi.fn();
		canKeep.mockReturnValue(true);
		keptFile.mockResolvedValue('blob:a');
		leave(stream);
		await plays('blob:a');
		expect(addresses()).toHaveLength(1);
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
