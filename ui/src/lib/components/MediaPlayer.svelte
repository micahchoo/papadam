<script lang="ts">
	import { onDestroy } from 'svelte';
	import { canKeep, keptFile } from '$lib/keep';
	import * as m from '$lib/i18n/messages';
	import { placeIn, rememberPlace } from '$lib/resume';
	import { attachHls } from '$lib/hls';
	import type { HlsHandle } from '$lib/hls';
	import {
		selectedMediaDuration,
		playbackPosition,
		playerSkipSeconds,
		defaultQuality
	} from '$lib/stores';

	/** Minimal annotation shape MediaPlayer needs for image overlays. */
	export interface ImageAnnotation {
		media_target: string;
		/** Absolute URL from MinIO — guaranteed non-null by caller. */
		annotation_image: string;
	}

	interface Props {
		src?: string;
		/** The converted streams of src. When they do not play, the player uses src. */
		streamUrl?: string;
		/** Set it when the name of the file does not tell sound from video, as with .webm */
		sound?: boolean;
		autoplay?: boolean;
		controls?: boolean;
		/** Image annotations to overlay during playback (type='image', annotation_image set). */
		imageAnnotations?: ImageAnnotation[];
		/** WebVTT caption URL from the transcript worker. Empty string = no captions. */
		transcriptUrl?: string;
		/** The uuid of the recording: the player continues where the person stopped, and uses the copy on this device. */
		resumeId?: string;
	}

	const {
		src = '',
		streamUrl = '',
		sound = false,
		autoplay = false,
		controls = true,
		imageAnnotations = [],
		transcriptUrl = '',
		resumeId = ''
	}: Props = $props();

	let videoEl = $state<HTMLVideoElement | null>(null);
	let audioEl = $state<HTMLAudioElement | null>(null);
	let hlsHandle: HlsHandle | null = null;
	let hlsError = $state('');

	const isAudio = $derived(
		sound || src.startsWith('data:audio') || /\.(mp3|ogg|wav|flac|aac|m4a)(\?|$)/i.test(src)
	);

	const isImage = $derived(
		/\.(jpe?g|png|gif|webp|bmp|svg)(\?|$)/i.test(src)
	);

	/** Parse "t=start,end" → [start, end] in seconds, or null if malformed.
	 *  Accepts both decimal seconds (t=1.5,10) and MM:SS format (t=01:30,10:00). */
	function parseMediaTarget(target: string): [number, number] | null {
		const clean = target.replace(/\s+/g, '').replace(/^t=/, '');
		// Try MM:SS,MM:SS first
		const mmss = /^(\d{1,2}):(\d{2}),(\d{1,2}):(\d{2})$/.exec(clean);
		if (mmss?.[1] && mmss[2] && mmss[3] && mmss[4]) {
			return [
				parseInt(mmss[1]) * 60 + parseInt(mmss[2]),
				parseInt(mmss[3]) * 60 + parseInt(mmss[4])
			];
		}
		// Decimal seconds
		const parts = clean.split(',').map(Number);
		const start = parts[0];
		const end = parts[1];
		if (parts.length === 2 && start !== undefined && end !== undefined && !isNaN(start) && !isNaN(end)) {
			return [start, end];
		}
		return null;
	}

	/** Image URL of the annotation whose time range covers the current position, or null. */
	const activeOverlayImage = $derived(
		imageAnnotations.find((a) => {
			const range = parseMediaTarget(a.media_target);
			return range !== null && $playbackPosition >= range[0] && $playbackPosition <= range[1];
		})?.annotation_image ?? null
	);

	/** Map UIConfig quality to HLS.js startLevel. -1 = auto, 0 = lowest, Infinity = highest. */
	function qualityToStartLevel(q: string): number {
		if (q === 'low') return 0;
		if (q === 'high') return Infinity;
		// 'medium' and 'auto' both use HLS auto-selection (-1)
		return -1;
	}

	/** The copy on this device: null while it looks, empty when there is none */
	let kept = $state<string | null>('');
	$effect(() => {
		if (!resumeId || !canKeep()) return;
		let found: string | null = null;
		let gone = false;
		kept = null;
		void keptFile(resumeId).catch(() => null).then((url) => {
			found = url;
			if (gone && url) URL.revokeObjectURL(url);
			else kept = url ?? '';
		});
		return () => {
			gone = true;
			if (found) URL.revokeObjectURL(found);
		};
	});

	/** The stream that did not play here */
	let brokenStream = $state('');
	const playing = $derived(kept || (streamUrl && streamUrl !== brokenStream ? streamUrl : src));
	let continueAt = 0;

	/** The stream did not play: go on with the original file from the same place. */
	function useOriginal(): boolean {
		if (playing === src) return false;
		continueAt = (isAudio ? audioEl : videoEl)?.currentTime ?? 0;
		if (kept) kept = '';
		else brokenStream = streamUrl;
		return true;
	}

	$effect(() => {
		const el = isAudio ? audioEl : videoEl;
		if (el && src && kept !== null) {
			hlsHandle?.destroy();
			hlsError = '';
			hlsHandle = attachHls(el, playing, qualityToStartLevel($defaultQuality), (msg) => {
				if (!useOriginal()) hlsError = msg;
			});
		}
		return () => {
			hlsHandle?.destroy();
			hlsHandle = null;
		};
	});

	let resumedAt = $state<number | null>(null);
	let savedAt = 0;
	/** A clip of a note is not the place where the person stopped */
	let inSnippet = false;

	function fromTheStart(): void {
		const el = isAudio ? audioEl : videoEl;
		if (el) el.currentTime = 0;
		if (resumeId) rememberPlace(resumeId, 0, Infinity);
		resumedAt = null;
	}

	const clock = (s: number): string => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, '0')}`;

	function onLoadedMetadata(e: Event) {
		const el = e.target as HTMLMediaElement;
		selectedMediaDuration.set(el.duration);
		if (continueAt > 0) {
			el.currentTime = continueAt;
			continueAt = 0;
			return;
		}
		// A snippet that was asked for already goes first
		const place = resumeId && el.currentTime === 0 ? placeIn(resumeId, el.duration) : null;
		if (place !== null) {
			el.currentTime = place;
			resumedAt = place;
		}
	}

	function onTimeUpdate(e: Event) {
		const el = e.target as HTMLMediaElement;
		playbackPosition.set(el.currentTime);
		if (resumeId && !el.paused && !inSnippet && Math.abs(el.currentTime - savedAt) >= 5) {
			savedAt = el.currentTime;
			rememberPlace(resumeId, el.currentTime, el.duration);
		}
	}

	/** Play a specific time range. Called by parent route component. */
	export function playSnippet(start: number, end: number): void {
		const el = isAudio ? audioEl : videoEl;
		if (!el) return;
		inSnippet = true;
		el.currentTime = start;
		void el.play();
		const stop = () => {
			if (el.currentTime >= end) {
				el.pause();
				inSnippet = false;
				el.removeEventListener('timeupdate', stop);
			}
		};
		el.addEventListener('timeupdate', stop);
	}

	let resumeLater = false;

	/** Silence while a person speaks; resume() goes on only if it was playing. */
	export function pause(): void {
		const el = isAudio ? audioEl : videoEl;
		resumeLater = !!el && !el.paused;
		el?.pause();
	}

	export function resume(): void {
		if (resumeLater) void (isAudio ? audioEl : videoEl)?.play();
		resumeLater = false;
	}

	/** Skip playback by delta seconds (negative = rewind). */
	function skip(delta: number): void {
		const el = isAudio ? audioEl : videoEl;
		if (!el) return;
		el.currentTime = Math.max(0, Math.min(el.duration, el.currentTime + delta));
	}

	onDestroy(() => {
		hlsHandle?.destroy();
	});
</script>

<div class="media-player-container pb-5">
	{#if src}
		{#if isImage}
			<img src={kept || src} alt="Media" class="w-full rounded" />
		{:else}
			<div class="relative">
				{#if isAudio}
					<audio
						bind:this={audioEl}
						{controls}
						{autoplay}
						class="w-full"
						onloadedmetadata={onLoadedMetadata}
						onerror={useOriginal}
						ontimeupdate={onTimeUpdate}
					>
						Your browser does not support the audio element.
					</audio>
				{:else}
					<video
						bind:this={videoEl}
						{controls}
						{autoplay}
						class="h-full w-full bg-black"
						onloadedmetadata={onLoadedMetadata}
						onerror={useOriginal}
						ontimeupdate={onTimeUpdate}
					>
						<track kind="captions" src={transcriptUrl} label="Captions" default={!!transcriptUrl} />
						Your browser does not support the video element.
					</video>
				{/if}
				{#if activeOverlayImage}
					<div
						class="pointer-events-none absolute inset-0 flex items-center justify-center bg-black/60"
					>
						<img
							src={activeOverlayImage}
							alt="Pinned annotation"
							class="max-h-full max-w-full object-contain"
						/>
					</div>
				{/if}
			</div>
			{#if resumedAt !== null}
				<p class="mt-2 font-body text-sm">
					{m.resume_note({ time: clock(resumedAt) })}
					<button class="px-2 py-1 underline" onclick={fromTheStart}>{m.resume_start()}</button>
				</p>
			{/if}
			<!-- Phase 5: waveform renderer — gated by showWaveform store -->
			<div class="mt-2 flex items-center justify-center gap-4">
				<button
					onclick={() => skip(-$playerSkipSeconds[0])}
					class="rounded bg-gray-200 px-3 py-1 text-sm text-gray-700 hover:bg-gray-300"
					aria-label="Skip back {$playerSkipSeconds[0]} seconds"
				>
					← {$playerSkipSeconds[0]}s
				</button>
				<button
					onclick={() => skip($playerSkipSeconds[1])}
					class="rounded bg-gray-200 px-3 py-1 text-sm text-gray-700 hover:bg-gray-300"
					aria-label="Skip forward {$playerSkipSeconds[1]} seconds"
				>
					{$playerSkipSeconds[1]}s →
				</button>
			</div>
			{#if hlsError}
				<p class="mt-2 rounded bg-red-100 px-3 py-2 text-sm text-red-700" role="alert">{hlsError}</p>
			{/if}
		{/if}
	{:else}
		<video {controls} class="w-full bg-black"><track kind="captions" /></video>
	{/if}
</div>
