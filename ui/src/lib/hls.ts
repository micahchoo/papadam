import Hls from 'hls.js';
import { get } from 'svelte/store';
import { lowData } from '#lib/this-phone.ts';

/** Seconds of sound that a phone with little data fetches before they are played */
const LITTLE = 30;

export interface HlsHandle {
	hls: Hls | null;
	destroy: () => void;
}

/**
 * Attach an HLS stream (or direct src) to a media element.
 * Caller provides startLevel. A phone that uses little data stays at the smallest
 * stream; an iPhone chooses by itself (it plays the list without hls.js).
 * Returns a handle with the Hls instance (if created) and a destroy function.
 */
export function attachHls(
	el: HTMLMediaElement,
	url: string,
	startLevel?: number,
	onError?: (message: string) => void
): HlsHandle {
	if (url.includes('.m3u8') && Hls.isSupported()) {
		const hls = new Hls({
			enableWorker: false,
			startLevel: startLevel ?? -1,
			...(get(lowData) ? { startLevel: 0, maxMaxBufferLength: LITTLE } : {})
		});
		if (get(lowData)) hls.autoLevelCapping = 0;
		hls.on(Hls.Events.ERROR, (_event, data) => {
			if (data.fatal) {
				onError?.(`Playback error: ${data.type}`);
			}
		});
		hls.loadSource(url);
		hls.attachMedia(el);
		return {
			hls,
			destroy: () => hls.destroy()
		};
	}
	el.src = url;
	return { hls: null, destroy: () => {} };
}
