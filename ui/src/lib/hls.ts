import { get } from 'svelte/store';
import * as m from '#lib/i18n/messages.js';
import { lowData } from '#lib/this-phone.ts';

/** Seconds of sound that a phone with little data fetches before they are played */
const LITTLE = 30;
/** The same before a person presses play: one piece. Pieces last 10 s, some a little
 * less, and the library fetches another one when it has less than this. */
const ONE_PIECE = 5;

export interface HlsHandle {
	destroy: () => void;
}

/**
 * Attach an HLS stream (or direct src) to a media element.
 * Caller provides startLevel. A phone that uses little data stays at the smallest
 * stream; an old iPhone chooses by itself (it plays the list without hls.js).
 * hls.js is large and most pages play nothing, so it comes with the first stream.
 * play() can be called at once: the element waits for its source.
 */
export function attachHls(
	el: HTMLMediaElement,
	url: string,
	startLevel?: number,
	onError?: (message: string) => void
): HlsHandle {
	if (!url.includes('.m3u8') || !('MediaSource' in window || 'ManagedMediaSource' in window)) {
		el.src = url;
		return { destroy: () => {} };
	}

	// Else play() would start the recording from before while hls.js is on its way
	if (el.hasAttribute('src')) {
		el.removeAttribute('src');
		el.load();
	}

	let destroyed = false;
	let stop = (): void => undefined;

	async function start(): Promise<void> {
		const { default: Hls } = await import('hls.js');
		if (destroyed) return;
		if (!Hls.isSupported()) {
			el.src = url;
			return;
		}
		const hls = new Hls({
			enableWorker: false,
			// In bytes: about half a minute of a large picture, and minutes of sound
			maxBufferSize: 8e6,
			// The test fetches the first piece a second time, in a larger size
			testBandwidth: false,
			startLevel: get(lowData) ? 0 : (startLevel ?? -1)
		});
		hls.on(Hls.Events.ERROR, (_event, data) => {
			if (data.fatal) {
				onError?.(`Playback error: ${data.type}`);
			}
		});
		hls.loadSource(url);
		// play() can come before the library
		let played = !el.paused;
		const limit = (): void => {
			const low = get(lowData);
			const most = low ? LITTLE : Hls.DefaultConfig.maxMaxBufferLength;
			hls.autoLevelCapping = low ? 0 : -1;
			hls.config.maxMaxBufferLength = played ? most : ONE_PIECE;
		};
		const onPlay = (): void => {
			played = true;
			limit();
		};
		el.addEventListener('play', onPlay, { once: true });
		// Only now, because loadSource() takes the limit away. 0 is always the smallest:
		// the library sorts the streams. Also reaches what plays when the choice changes.
		const forget = lowData.subscribe(limit);
		stop = () => {
			forget();
			el.removeEventListener('play', onPlay);
			hls.destroy();
		};
		hls.attachMedia(el);
	}
	void start().catch(() => {
		if (!destroyed) onError?.(m.error_load_failed());
	});

	return {
		destroy: () => {
			destroyed = true;
			stop();
		}
	};
}
