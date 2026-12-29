/** What a person meets where a note has a sound or a video. */

import * as m from '#lib/i18n/messages.js';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/svelte';

vi.mock('#lib/hls.ts', () => ({ attachHls: vi.fn(() => ({ destroy: vi.fn() })) }));

const keptFile = vi.hoisted(() => vi.fn());
vi.mock('#lib/keep.ts', () => ({ keptFile }));

import { attachHls } from '#lib/hls.ts';
import AnnotationMedia from './AnnotationMedia.svelte';

const src = 'https://example.com/a_.m3u8';
const play = vi.spyOn(HTMLMediaElement.prototype, 'play');
beforeEach(() => {
	vi.mocked(attachHls).mockClear();
	play.mockReset().mockResolvedValue();
});

describe('AnnotationMedia', () => {
	it('fetches nothing before somebody wants to hear it, then plays at one press', async () => {
		render(AnnotationMedia, { src, mediaType: 'audio', name: 'Asha' });
		expect(attachHls).not.toHaveBeenCalled();
		await fireEvent.click(screen.getByRole('button', { name: `${m.guide_play()}: Asha` }));
		expect(vi.mocked(attachHls).mock.lastCall?.[1]).toBe(src);
		expect(play).toHaveBeenCalled();
	});

	it.each([
		['audio', m.guide_play(), m.note_kind_audio()],
		['video', m.play_start(), m.note_kind_video()]
	] as const)('the player of %s takes the focus of the button', async (mediaType, press, kind) => {
		render(AnnotationMedia, { src, mediaType, name: 'Asha' });
		const button = screen.getByRole('button', { name: `${press}: Asha` });
		button.focus();
		await fireEvent.click(button);
		expect(document.activeElement).toBe(screen.getByLabelText(`${kind}: Asha`));
	});

	it('begins by itself where the page says so, and leaves the focus alone', () => {
		render(AnnotationMedia, { src, mediaType: 'audio', autoplay: true });
		expect(screen.queryByRole('button')).toBeNull();
		expect(screen.getByLabelText(m.note_kind_audio())).toHaveProperty('autoplay', true);
		expect(document.activeElement).toBe(document.body);
	});

	it('stays quiet when a browser refuses to play', async () => {
		play.mockRejectedValue(new DOMException('no', 'NotAllowedError'));
		render(AnnotationMedia, { src, mediaType: 'audio' });
		await fireEvent.click(screen.getByRole('button', { name: m.guide_play() }));
		expect(screen.getByLabelText(m.note_kind_audio())).toBeInTheDocument();
	});

	it('plays the copy on this device when the stream fails, without a second press', async () => {
		keptFile.mockResolvedValue('/kept/file/n1/a_.m3u8');
		render(AnnotationMedia, { src, mediaType: 'audio', noteId: 'n1' });
		await fireEvent.click(screen.getByRole('button'));
		vi.spyOn(
			screen.getByLabelText<HTMLMediaElement>(m.note_kind_audio()),
			'paused',
			'get'
		).mockReturnValue(false);
		play.mockClear();
		vi.mocked(attachHls).mock.lastCall?.[3]?.('no network');
		await waitFor(() =>
			expect(vi.mocked(attachHls).mock.lastCall?.[1]).toBe('/kept/file/n1/a_.m3u8')
		);
		expect(keptFile).toHaveBeenCalledWith('n1', src);
		expect(play).toHaveBeenCalled();
	});

	it('says it when nothing plays, and plays at the next try', async () => {
		keptFile.mockResolvedValue(null);
		render(AnnotationMedia, { src, mediaType: 'audio', noteId: 'n1' });
		await fireEvent.click(screen.getByRole('button'));
		vi.mocked(attachHls).mock.lastCall?.[3]?.('no network');
		expect(await screen.findByRole('alert')).toHaveTextContent(m.note_failed());
		const again = screen.getByRole('button');
		expect(document.activeElement).toBe(again);
		await fireEvent.click(again);
		expect(screen.queryByRole('alert')).toBeNull();
		expect(vi.mocked(attachHls).mock.lastCall?.[1]).toBe(src);
	});

	it('says it too when the kept copy does not play', async () => {
		keptFile.mockResolvedValue('/kept/file/n1/a_.m3u8');
		render(AnnotationMedia, { src, mediaType: 'audio', noteId: 'n1' });
		await fireEvent.click(screen.getByRole('button'));
		vi.mocked(attachHls).mock.lastCall?.[3]?.('no network');
		await waitFor(() => expect(attachHls).toHaveBeenCalledTimes(2));
		vi.mocked(attachHls).mock.lastCall?.[3]?.('broken');
		expect(await screen.findByRole('alert')).toBeVisible();
	});
});
