/**
 * Unit tests for MediaPlayer.svelte
 */

import { vi, describe, it, expect, beforeEach } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/svelte';

vi.mock('$lib/hls', () => ({
	attachHls: vi.fn(() => ({ hls: null, destroy: vi.fn() }))
}));

vi.mock('$lib/stores', async () => {
	const { writable } = await import('svelte/store');
	return {
		selectedMediaDuration: writable(null),
		playbackPosition: writable(0),
		playerSkipSeconds: writable([10, 30]),
		defaultQuality: writable('auto')
	};
});

import { attachHls } from '$lib/hls';
import MediaPlayer from './MediaPlayer.svelte';
import { playerSkipSeconds } from '$lib/stores';

 
const set = (store: unknown, value: unknown) => (store as any).set(value);

describe('MediaPlayer', () => {
	beforeEach(() => {
		set(playerSkipSeconds, [10, 30]);
	});

	it('renders a video element when src is a video URL', () => {
		render(MediaPlayer, { props: { src: 'https://example.com/video.mp4' } });
		expect(
			screen.getByText(/browser does not support the video element/i)
		).toBeInTheDocument();
	});

	it('renders an audio element when src is an audio URL', () => {
		render(MediaPlayer, { props: { src: 'https://example.com/track.mp3' } });
		expect(
			screen.getByText(/browser does not support the audio element/i)
		).toBeInTheDocument();
	});

	it('renders an img element when src is an image URL', () => {
		render(MediaPlayer, { props: { src: 'https://example.com/photo.jpg' } });
		expect(screen.getByAltText('Media')).toBeInTheDocument();
	});

	it('renders fallback video element when src is empty', () => {
		render(MediaPlayer, { props: { src: '' } });
		expect(screen.queryByText(/Skip/i)).not.toBeInTheDocument();
	});

	it('renders skip buttons with correct seconds from store', () => {
		set(playerSkipSeconds, [5, 15]);
		render(MediaPlayer, { props: { src: 'https://example.com/video.mp4' } });
		expect(screen.getByLabelText('Skip back 5 seconds')).toBeInTheDocument();
		expect(screen.getByLabelText('Skip forward 15 seconds')).toBeInTheDocument();
	});

	it('skip buttons reflect default skip seconds when store unchanged', () => {
		render(MediaPlayer, { props: { src: 'https://example.com/video.mp4' } });
		expect(screen.getByLabelText('Skip back 10 seconds')).toBeInTheDocument();
		expect(screen.getByLabelText('Skip forward 30 seconds')).toBeInTheDocument();
	});

	it('does not render skip buttons for image media', () => {
		render(MediaPlayer, { props: { src: 'https://example.com/photo.png' } });
		expect(screen.queryByLabelText(/Skip/)).not.toBeInTheDocument();
	});

	it('handles src with query parameters for type detection', () => {
		render(MediaPlayer, {
			props: { src: 'https://cdn.example.com/track.mp3?token=abc' }
		});
		expect(
			screen.getByText(/browser does not support the audio element/i)
		).toBeInTheDocument();
	});

	it('treats unknown extension as video (default branch)', () => {
		render(MediaPlayer, {
			props: { src: 'https://cdn.example.com/stream.m3u8' }
		});
		expect(
			screen.getByText(/browser does not support the video element/i)
		).toBeInTheDocument();
	});

	it('plays the stream, and the original from the same place when the stream fails', async () => {
		localStorage.clear();
		const { container } = render(MediaPlayer, {
			props: { src: 'https://example.com/t.webm', streamUrl: 'https://example.com/main.m3u8', sound: true }
		});
		const el = container.querySelector('audio') as HTMLAudioElement;
		expect(vi.mocked(attachHls).mock.lastCall?.[1]).toBe('https://example.com/main.m3u8');
		el.currentTime = 42;
		vi.mocked(attachHls).mock.lastCall?.[3]?.('broken');
		await waitFor(() => expect(vi.mocked(attachHls).mock.lastCall?.[1]).toBe('https://example.com/t.webm'));
		el.currentTime = 0;
		await fireEvent(el, new Event('loadedmetadata'));
		expect(el.currentTime).toBe(42);
		expect(screen.queryByRole('alert')).toBeNull();
	});

	// ── Continue where the person stopped ────────────────────────────────────

	function play(resumeId: string) {
		const { container, component } = render(MediaPlayer, { props: { src: 'https://example.com/t.mp3', resumeId } });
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

	it('continues where the person stopped, and offers the start', async () => {
		localStorage.clear();
		await play('rec').at(125);
		cleanup();
		const second = play('rec');
		await second.ready();
		expect(second.el.currentTime).toBe(125);
		expect(screen.getByText(/2:05/)).toBeInTheDocument();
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
});
