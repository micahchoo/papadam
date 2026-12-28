/**
 * Unit tests for AnnotationMedia.svelte (primitive)
 *
 * Verifies correct media element rendering based on mediaType prop
 * (audio vs video) and fallback text content.
 */

import * as m from '#lib/i18n/messages.js';
import { vi, describe, it, expect } from 'vitest';
import { render, screen, waitFor } from '@testing-library/svelte';

// ── Mock HLS ───────────────────────────────────────────────────────────────────
vi.mock('#lib/hls.ts', () => ({
	attachHls: vi.fn(() => ({
		destroy: vi.fn()
	}))
}));

const keptFile = vi.hoisted(() => vi.fn());
vi.mock('#lib/keep.ts', () => ({ keptFile }));

import { attachHls } from '#lib/hls.ts';
import AnnotationMedia from './AnnotationMedia.svelte';

describe('AnnotationMedia', () => {
	// ── Audio rendering ──────────────────────────────────────────────────────

	it('renders audio element with fallback text for audio type', () => {
		render(AnnotationMedia, {
			props: { src: 'https://example.com/clip.mp3', mediaType: 'audio' }
		});
		expect(screen.getByText(m.player_cannot())).toBeInTheDocument();
	});

	// ── Video rendering ──────────────────────────────────────────────────────

	it('renders video element with fallback text for video type', () => {
		render(AnnotationMedia, {
			props: { src: 'https://example.com/clip.mp4', mediaType: 'video' }
		});
		expect(screen.getByText(m.player_cannot())).toBeInTheDocument();
	});

	// ── HLS start level ──────────────────────────────────────────────────────

	it('accepts hlsStartLevel prop without error', () => {
		render(AnnotationMedia, {
			props: {
				src: 'https://example.com/stream.m3u8',
				mediaType: 'video',
				hlsStartLevel: 0
			}
		});
		expect(screen.getByText(m.player_cannot())).toBeInTheDocument();
	});

	// ── Adversarial ──────────────────────────────────────────────────────────

	it('renders without error when src is empty string', () => {
		render(AnnotationMedia, {
			props: { src: '', mediaType: 'audio' }
		});
		// Empty src still renders the element with fallback text
		expect(screen.getByText(m.player_cannot())).toBeInTheDocument();
	});

	it('plays the copy on this device when the stream fails', async () => {
		keptFile.mockResolvedValue('/kept/file/n1/a_.m3u8');
		render(AnnotationMedia, {
			props: { src: 'https://example.com/a_.m3u8', mediaType: 'audio', noteId: 'n1' }
		});
		vi.mocked(attachHls).mock.lastCall?.[3]?.('no network');
		await waitFor(() =>
			expect(vi.mocked(attachHls).mock.lastCall?.[1]).toBe('/kept/file/n1/a_.m3u8')
		);
		expect(keptFile).toHaveBeenCalledWith('n1', 'https://example.com/a_.m3u8');
	});
});
