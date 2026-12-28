/**
 * Unit tests for MediaPlayer.svelte
 */

import * as m from '#lib/i18n/messages.js';
import { vi, describe, it, expect, beforeEach } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/svelte';

vi.mock('#lib/hls.ts', () => ({
	attachHls: vi.fn(() => ({ hls: null, destroy: vi.fn() }))
}));

vi.mock('#lib/stores.ts', async () => {
	const { writable } = await import('svelte/store');
	return {
		selectedMediaDuration: writable(null),
		playbackPosition: writable(0),
		playerSkipSeconds: writable([10, 30]),
		defaultQuality: writable('auto'),
		showWaveform: writable(true)
	};
});

import { attachHls } from '#lib/hls.ts';
import MediaPlayer from './MediaPlayer.svelte';
import PageOfPlayer from './MediaPlayer.page.svelte';
import { playerSkipSeconds } from '#lib/stores.ts';

const set = (store: unknown, value: unknown) => (store as any).set(value);

describe('MediaPlayer', () => {
	beforeEach(() => {
		set(playerSkipSeconds, [10, 30]);
	});

	it('renders a video element when src is a video URL', () => {
		render(MediaPlayer, { props: { src: 'https://example.com/video.mp4' } });
		expect(screen.getByText(m.player_cannot())).toBeInTheDocument();
	});

	it('renders an audio element when src is an audio URL', () => {
		render(MediaPlayer, { props: { src: 'https://example.com/track.mp3' } });
		expect(screen.getByText(m.player_cannot())).toBeInTheDocument();
	});

	it('renders an img element when src is an image URL', () => {
		render(MediaPlayer, { props: { src: 'https://example.com/photo.jpg' } });
		expect(screen.getByAltText(m.upload_file())).toBeInTheDocument();
	});

	it('renders fallback video element when src is empty', () => {
		render(MediaPlayer, { props: { src: '' } });
		expect(screen.queryByLabelText(m.player_back({ seconds: '10' }))).not.toBeInTheDocument();
	});

	it('renders skip buttons with correct seconds from store', () => {
		set(playerSkipSeconds, [5, 15]);
		render(MediaPlayer, { props: { src: 'https://example.com/video.mp4' } });
		expect(screen.getByLabelText(m.player_back({ seconds: '5' }))).toBeInTheDocument();
		expect(screen.getByLabelText(m.player_forward({ seconds: '15' }))).toBeInTheDocument();
	});

	it('skip buttons reflect default skip seconds when store unchanged', () => {
		render(MediaPlayer, { props: { src: 'https://example.com/video.mp4' } });
		expect(screen.getByLabelText(m.player_back({ seconds: '10' }))).toBeInTheDocument();
		expect(screen.getByLabelText(m.player_forward({ seconds: '30' }))).toBeInTheDocument();
	});

	it('does not render skip buttons for image media', () => {
		render(MediaPlayer, { props: { src: 'https://example.com/photo.png' } });
		expect(screen.queryByLabelText(m.player_back({ seconds: '10' }))).not.toBeInTheDocument();
	});

	it('handles src with query parameters for type detection', () => {
		render(MediaPlayer, {
			props: { src: 'https://cdn.example.com/track.mp3?token=abc' }
		});
		expect(screen.getByText(m.player_cannot())).toBeInTheDocument();
	});

	it('treats unknown extension as video (default branch)', () => {
		render(MediaPlayer, {
			props: { src: 'https://cdn.example.com/stream.m3u8' }
		});
		expect(screen.getByText(m.player_cannot())).toBeInTheDocument();
	});

	it('plays the stream, and the original from the same place when the stream fails', async () => {
		localStorage.clear();
		const { container } = render(MediaPlayer, {
			props: {
				src: 'https://example.com/t.webm',
				streamUrl: 'https://example.com/main.m3u8',
				sound: true
			}
		});
		const el = container.querySelector('audio') as HTMLAudioElement;
		expect(vi.mocked(attachHls).mock.lastCall?.[1]).toBe('https://example.com/main.m3u8');
		el.currentTime = 42;
		vi.mocked(attachHls).mock.lastCall?.[3]?.('broken');
		await waitFor(() =>
			expect(vi.mocked(attachHls).mock.lastCall?.[1]).toBe('https://example.com/t.webm')
		);
		el.currentTime = 0;
		await fireEvent(el, new Event('loadedmetadata'));
		expect(el.currentTime).toBe(42);
		expect(screen.queryByRole('alert')).toBeNull();
	});

	// ── Continue where the person stopped ────────────────────────────────────

	function play(resumeId: string) {
		const { container, component } = render(MediaPlayer, {
			props: { src: 'https://example.com/t.mp3', resumeId }
		});
		const el = container.querySelector('audio') as HTMLAudioElement;
		// jsdom has no real player
		let time = 0;
		Object.defineProperties(el, {
			duration: { value: 600 },
			paused: { value: false },
			currentTime: { get: () => time, set: (t: number) => (time = t) }
		});
		el.play = () => Promise.resolve();
		el.pause = () => undefined;
		const at = (seconds: number) => {
			time = seconds;
			return fireEvent(el, new Event('timeupdate'));
		};
		return { el, at, component, ready: () => fireEvent(el, new Event('loadedmetadata')) };
	}

	it('says nothing about a length that the browser does not know yet', async () => {
		const { container } = render(MediaPlayer, {
			props: { src: 'https://example.com/a.webm', sound: true }
		});
		const sound = container.querySelector('audio') as HTMLAudioElement;
		Object.defineProperty(sound, 'duration', { configurable: true, value: Infinity });
		await fireEvent(sound, new Event('loadedmetadata'));
		expect(container.textContent).not.toMatch(/Infinity|NaN/);

		Object.defineProperty(sound, 'duration', { configurable: true, value: 65 });
		await fireEvent(sound, new Event('durationchange'));
		expect(screen.getByText('1:05')).toBeInTheDocument();
	});

	it('continues where the person stopped, and offers the start', async () => {
		localStorage.clear();
		await play('rec').at(125);
		cleanup();
		const second = play('rec');
		await second.ready();
		expect(second.el.currentTime).toBe(125);
		expect(screen.getByText(/Continues at 2:05/)).toBeInTheDocument();
		await fireEvent.click(screen.getByText('From the start'));
		expect(second.el.currentTime).toBe(0);
	});

	it('a clip of a note does not change the place', async () => {
		localStorage.clear();
		const first = play('rec');
		await first.at(300);
		first.component.playSnippet(20, 40);
		await first.at(30);
		cleanup();
		const second = play('rec');
		await second.ready();
		expect(second.el.currentTime).toBe(300);
	});

	describe('answers in between', () => {
		const spokenAnswers = [
			{ uuid: 'a', media_target: 't=5,10', src: 'https://example.com/a.mp3', author: 'Asha' },
			{ uuid: 'b', media_target: 't=5,10', src: 'https://example.com/b.mp3', author: 'Ravi' }
		];

		function listen() {
			const { container } = render(MediaPlayer, {
				props: { src: 'https://example.com/t.mp3', spokenAnswers }
			});
			const el = container.querySelector('audio') as HTMLAudioElement;
			let time = 0;
			let paused = false;
			Object.defineProperties(el, {
				duration: { value: 600 },
				paused: { get: () => paused },
				currentTime: { get: () => time, set: (t: number) => (time = t) }
			});
			el.play = () => ((paused = false), Promise.resolve());
			el.pause = () => void (paused = true);
			const at = (seconds: number) => ((time = seconds), fireEvent(el, new Event('timeupdate')));
			const answer = () =>
				container.querySelector('[role=status] audio') as HTMLAudioElement | null;
			return { at, answer, isPaused: () => paused };
		}
		const turnOn = () => fireEvent.click(screen.getByLabelText(m.answers_between({ count: '2' })));

		it('waits for each answer in turn, then goes on', async () => {
			const { at, answer, isPaused } = listen();
			await turnOn();
			await at(9.8);
			expect(isPaused()).toBe(false);
			await at(10.05);
			expect(isPaused()).toBe(true);
			expect(screen.getByText(m.answers_of({ name: 'Asha' }))).toBeInTheDocument();
			await fireEvent(answer() as HTMLAudioElement, new Event('ended'));
			expect(screen.getByText(m.answers_of({ name: 'Ravi' }))).toBeInTheDocument();
			expect(isPaused()).toBe(true);
			// Where the browser refuses to start the sound by itself, this is the way on
			await fireEvent.click(screen.getByText(m.answers_skip()));
			expect(answer()).toBeNull();
			expect(isPaused()).toBe(false);
		});

		it('does not stop until the person asks for it', async () => {
			const { at, isPaused } = listen();
			await at(9.8);
			await at(10.05);
			expect(isPaused()).toBe(false);
		});
	});

	it('plays at the speed that the person chose', async () => {
		const { container } = render(MediaPlayer, { props: { src: 'https://example.com/t.mp3' } });
		await fireEvent.change(screen.getByLabelText(m.player_speed()), { target: { value: '0.5' } });
		const el = container.querySelector('audio') as HTMLAudioElement;
		expect([el.playbackRate, el.defaultPlaybackRate]).toEqual([0.5, 0.5]);
	});

	it('repeats the part between two marks until it is stopped', async () => {
		const { container } = render(MediaPlayer, { props: { src: 'https://example.com/a.mp3' } });
		const el = container.querySelector('audio') as HTMLAudioElement;
		const at = async (seconds: number): Promise<void> => {
			el.currentTime = seconds;
			await fireEvent(el, new Event('timeupdate'));
		};
		await at(10);
		await fireEvent.click(screen.getByRole('button', { name: m.repeat_from_here() }));
		await at(20);
		await fireEvent.click(
			screen.getByRole('button', { name: m.repeat_to_here({ start: '0:10' }) })
		);
		expect(el.currentTime).toBe(10);
		await at(20.2);
		expect(el.currentTime).toBe(10);
		await fireEvent.click(screen.getByRole('button', { name: m.repeat_stop() }));
		await at(20.2);
		expect(el.currentTime).toBe(20.2);
	});

	it.each([
		[false, 1],
		[true, 0]
	])(
		'hands the sound over when the page goes away, only while it plays (paused: %s)',
		(paused, calls) => {
			const onleave = vi.fn();
			// As the real one: the end of the stream stops the player and sets it back
			vi.mocked(attachHls).mockImplementationOnce((media) => ({
				hls: null,
				destroy: () => {
					Object.defineProperty(media, 'paused', { value: true, configurable: true });
					media.currentTime = 0;
				}
			}));
			const { container, unmount } = render(MediaPlayer, {
				props: { src: 'https://example.com/a.mp3', onleave }
			});
			const el = container.querySelector('audio') as HTMLAudioElement;
			Object.defineProperty(el, 'paused', { value: paused, configurable: true });
			el.currentTime = 33;
			unmount();
			expect(onleave).toHaveBeenCalledTimes(calls);
			if (calls) expect(onleave).toHaveBeenCalledWith(33);
		}
	);
});

describe('another sound of the same recording', () => {
	const src = 'https://example.com/a.mp3';
	const load = (el: HTMLAudioElement) => fireEvent(el, new Event('loadedmetadata'));
	const last = () => vi.mocked(attachHls).mock.calls.at(-1)?.[1];

	it('changes to the clearer sound at the same second, and plays on', async () => {
		const play = vi.spyOn(HTMLMediaElement.prototype, 'play').mockResolvedValue();
		render(MediaPlayer, { props: { src, cleanUrl: 'https://example.com/clean.m4a' } });
		const el = document.querySelector('audio');
		if (!el) throw new Error('no player');
		await waitFor(() => expect(last()).toBe(src));
		el.currentTime = 12;
		Object.defineProperty(el, 'paused', { configurable: true, value: false });
		await fireEvent.click(screen.getByLabelText(m.clean_listen()));
		await waitFor(() => expect(last()).toBe('https://example.com/clean.m4a'));
		el.currentTime = 0;
		await load(el);
		expect(el.currentTime).toBe(12);
		expect(play).toHaveBeenCalledOnce();
		await fireEvent.click(screen.getByLabelText(m.clean_listen()));
		await waitFor(() => expect(last()).toBe(src));
	});

	it.each([
		[`${src}?sign=1`, `${src}?sign=2`],
		['https://example.com/api/v1/files/99-ab/archive/a.mp3', '/api/v1/files/100-cd/archive/a.mp3']
	])('plays on when only the signature of the link is new: %s', async (first, second) => {
		const { rerender } = render(MediaPlayer, { props: { src: first } });
		await waitFor(() => expect(last()).toBe(first));
		const before = vi.mocked(attachHls).mock.calls.length;
		await rerender({ src: second });
		await new Promise((resolve) => setTimeout(resolve, 20));
		expect(vi.mocked(attachHls).mock.calls).toHaveLength(before);
		await rerender({ src: 'https://example.com/b.mp3?sign=2' });
		await waitFor(() => expect(last()).toBe('https://example.com/b.mp3?sign=2'));
	});

	it('plays on when the page gets the same recording again', async () => {
		vi.stubGlobal('caches', {
			open: vi.fn().mockResolvedValue({ match: vi.fn().mockResolvedValue(undefined) }),
			match: vi.fn().mockResolvedValue(undefined),
			has: vi.fn().mockResolvedValue(false)
		});
		const { rerender } = render(PageOfPlayer, { recording: { uuid: 'u', upload: src } });
		await waitFor(() => expect(last()).toBe(src));
		await new Promise((resolve) => setTimeout(resolve, 20));
		const before = vi.mocked(attachHls).mock.calls.length;
		await rerender({ recording: { uuid: 'u', upload: src } });
		await new Promise((resolve) => setTimeout(resolve, 20));
		expect(vi.mocked(attachHls).mock.calls).toHaveLength(before);
		vi.unstubAllGlobals();
	});

	it('goes on from the same second when the converted stream is ready', async () => {
		const { rerender } = render(MediaPlayer, { props: { src } });
		const el = document.querySelector('audio');
		if (!el) throw new Error('no player');
		await waitFor(() => expect(last()).toBe(src));
		el.currentTime = 12;
		await rerender({ src, streamUrl: 'https://example.com/main.m3u8' });
		await waitFor(() => expect(last()).toBe('https://example.com/main.m3u8'));
		el.currentTime = 0;
		await load(el);
		expect(el.currentTime).toBe(12);
	});

	it('starts another recording at its start', async () => {
		const { rerender } = render(MediaPlayer, { props: { src } });
		const el = document.querySelector('audio');
		if (!el) throw new Error('no player');
		el.currentTime = 12;
		await rerender({ src: 'https://example.com/b.mp3' });
		await waitFor(() => expect(last()).toBe('https://example.com/b.mp3'));
		el.currentTime = 0;
		await load(el);
		expect(el.currentTime).toBe(0);
	});

	it('opens at the second of a shared link', async () => {
		render(MediaPlayer, { props: { src, startAt: 42 } });
		const el = document.querySelector('audio');
		if (!el) throw new Error('no player');
		await load(el);
		expect(el.currentTime).toBe(42);
		expect(screen.queryByLabelText(m.clean_listen())).toBeNull();
	});
});
