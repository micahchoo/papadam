<script lang="ts">
	import { onDestroy, untrack } from 'svelte';
	import type { Snippet } from 'svelte';
	import { canKeep, keptFile } from '#lib/keep.ts';
	import { clock } from '#lib/clock.ts';
	import * as m from '#lib/i18n/messages.js';
	import { placeIn, rememberPlace } from '#lib/resume.ts';
	import { attachHls } from '#lib/hls.ts';
	import type { HlsHandle } from '#lib/hls.ts';
	import { answersDue, partOf } from '#lib/note-time.ts';
	import type { SpokenAnswer } from '#lib/note-time.ts';
	import SoundShape from '#lib/components/SoundShape.svelte';
	import AnnotationMedia from '#lib/components/primitives/AnnotationMedia.svelte';
	import {
		selectedMediaDuration,
		playbackPosition,
		playerSkipSeconds,
		defaultQuality,
		showWaveform
	} from '#lib/stores.ts';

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
		/** The same with less wind and hum, when somebody made it */
		cleanUrl?: string;
		/** Start at this second, because a link says so */
		startAt?: number;
		/** Set it when the name of the file does not tell sound from video, as with .webm */
		sound?: boolean;
		autoplay?: boolean;
		controls?: boolean;
		/** Image annotations to overlay during playback (type='image', annotation_image set). */
		imageAnnotations?: ImageAnnotation[];
		/** Spoken notes, to play between the parts of the recording */
		spokenAnswers?: SpokenAnswer[];
		/** How loud each part is, 0 to 100, and where the notes are */
		soundShape?: number[];
		noteParts?: [number, number][];
		/** WebVTT caption URL from the transcript worker. Empty string = no captions. */
		transcriptUrl?: string;
		/** The uuid of the recording: the player continues where the person stopped, and uses the copy on this device. */
		resumeId?: string;
		/** The person leaves the page while it plays; it was at this second */
		onleave?: (seconds: number) => void;
		/** Lies on the picture, for places in it */
		overlay?: Snippet | undefined;
	}

	const {
		src = '',
		streamUrl = '',
		cleanUrl = '',
		startAt = 0,
		sound = false,
		autoplay = false,
		controls = true,
		imageAnnotations = [],
		spokenAnswers = [],
		soundShape = [],
		noteParts = [],
		transcriptUrl = '',
		resumeId = '',
		onleave = () => undefined,
		overlay
	}: Props = $props();

	let videoEl = $state<HTMLVideoElement | null>(null);
	let audioEl = $state<HTMLAudioElement | null>(null);
	let hlsHandle: HlsHandle | null = null;
	let hlsError = $state('');

	const isAudio = $derived(
		sound || src.startsWith('data:audio') || /\.(mp3|ogg|wav|flac|aac|m4a)(\?|$)/i.test(src)
	);

	const isImage = $derived(/\.(jpe?g|png|gif|webp|bmp|svg)(\?|$)/i.test(src));

	/** Image URL of the annotation whose time range covers the current position, or null. */
	const activeOverlayImage = $derived(
		imageAnnotations.find((a) => {
			const range = partOf(a.media_target);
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
	// Without $derived the effect runs again each time the page gets a new object
	// with the same uuid, and the player starts again
	const keptId = $derived(resumeId);
	$effect(() => {
		if (!keptId || !canKeep()) return;
		let found: string | null = null;
		let gone = false;
		kept = null;
		void keptFile(keptId)
			.catch(() => null)
			.then((url) => {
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
	let clearer = $state(false);
	/** The server signs a link anew in each answer. The file is the same. */
	const fileOf = (link: string): string | undefined =>
		link.replace(/^.*\/api\/v1\/files\/[^/]+\//, '').split('?')[0];
	const sameFile = (a: string, b: string): boolean => fileOf(a) === fileOf(b);
	let attached = '';
	const playing = $derived.by(() => {
		const wanted =
			clearer && cleanUrl
				? cleanUrl
				: kept || (streamUrl && streamUrl !== brokenStream ? streamUrl : src);
		// A new tag must not send the listener back to the start
		if (!sameFile(wanted, attached)) attached = wanted;
		return attached;
	});
	const hasSource = $derived(!!src);
	// svelte-ignore state_referenced_locally
	let continueAt = startAt;
	let playOn = false;
	let source = '';

	/** The stream did not play: go on with the original file from the same place. */
	function useOriginal(): boolean {
		if (sameFile(playing, src)) return false;
		if (clearer) clearer = false;
		else if (kept) kept = '';
		else brokenStream = streamUrl;
		return true;
	}

	// Must stay above the effect that attaches the stream: clean-ups run from top to
	// bottom, and the end of the stream sets the player back to 0.
	onDestroy(() => {
		if (current && !current.paused && !current.ended && !inSnippet) onleave(current.currentTime);
	});
	// bind:this is already empty when onDestroy runs
	let current: HTMLMediaElement | null = null;
	$effect(() => {
		current = (isAudio ? audioEl : videoEl) ?? current;
	});

	$effect(() => {
		const el = isAudio ? audioEl : videoEl;
		if (el && hasSource && kept !== null) {
			hlsHandle?.destroy();
			hlsError = '';
			const now = untrack(() => src);
			if (source && !sameFile(source, now)) {
				continueAt = 0;
				playOn = false;
			}
			source = now;
			hlsHandle = attachHls(el, playing, qualityToStartLevel($defaultQuality), (msg) => {
				if (!useOriginal()) hlsError = msg;
			});
		}
		return () => {
			// The same recording can get another file: its stream, a clearer sound,
			// the original after an error. The listener stays at their second.
			if (el && el.currentTime > 0) {
				continueAt = el.currentTime;
				playOn = !el.paused;
			}
			hlsHandle?.destroy();
			hlsHandle = null;
		};
	});

	const SPEEDS = [0.5, 0.75, 1, 1.25, 1.5, 2];
	let speed = $state(1);
	$effect(() => {
		const el = isAudio ? audioEl : videoEl;
		if (!el) return;
		// A new stream starts at the default speed
		el.defaultPlaybackRate = speed;
		el.playbackRate = speed;
	});

	let withAnswers = $state(false);
	/** The answers that play now, one after the other, while the recording waits */
	let answers = $state<SpokenAnswer[]>([]);
	let heardUntil = 0;

	function playAnswers(el: HTMLMediaElement, ended = false): void {
		const before = heardUntil;
		heardUntil = el.currentTime;
		if (!withAnswers || inSnippet || el.seeking || (el.paused && !ended)) return;
		const due = answersDue(spokenAnswers, before, el.currentTime, ended);
		if (!due.length) return;
		answers = due;
		el.pause();
	}

	function nextAnswer(): void {
		answers = answers.slice(1);
		const el = isAudio ? audioEl : videoEl;
		if (!answers.length && el && !el.ended) void el.play();
	}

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

	function onLoadedMetadata(e: Event) {
		const el = e.target as HTMLMediaElement;
		selectedMediaDuration.set(el.duration);
		if (continueAt > 0) {
			el.currentTime = continueAt;
			continueAt = 0;
			if (playOn) void el.play();
			playOn = false;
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
		if (loop && loop.to !== null && el.currentTime >= loop.to && !inSnippet) {
			el.currentTime = loop.from;
			return;
		}
		playAnswers(el);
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

	export function seek(seconds: number): void {
		const el = isAudio ? audioEl : videoEl;
		if (!el) return;
		el.currentTime = seconds;
		playbackPosition.set(seconds);
	}

	/** Skip playback by delta seconds (negative = rewind). */
	function skip(delta: number): void {
		const el = isAudio ? audioEl : videoEl;
		if (!el) return;
		el.currentTime = Math.max(0, Math.min(el.duration, el.currentTime + delta));
	}

	/** The part that plays again and again; without an end it still waits for one */
	let loop = $state<{ from: number; to: number | null } | null>(null);

	function markLoop(): void {
		const at = $playbackPosition;
		if (loop?.to === null && at > loop.from) {
			loop = { from: loop.from, to: at };
			seek(loop.from);
		} else loop = { from: at, to: null };
	}
</script>

<div class="media-player-container pb-5">
	{#if src}
		{#if isImage}
			<div class="relative">
				<img src={kept || src} alt={m.upload_file()} class="w-full" />
				{@render overlay?.()}
			</div>
		{:else}
			<div class="relative">
				{#if isAudio}
					<!-- svelte-ignore a11y_autoplay (only after the person asks to hear it) -->
					<audio
						bind:this={audioEl}
						{controls}
						{autoplay}
						class="w-full"
						onplay={() => (answers = [])}
						onended={(e) => playAnswers(e.currentTarget, true)}
						onloadedmetadata={onLoadedMetadata}
						onerror={useOriginal}
						ontimeupdate={onTimeUpdate}
					>
						{m.player_cannot()}
					</audio>
				{:else}
					<!-- svelte-ignore a11y_autoplay (only after the person asks to hear it) -->
					<video
						bind:this={videoEl}
						{controls}
						{autoplay}
						class="h-full w-full bg-black"
						onplay={() => (answers = [])}
						onended={(e) => playAnswers(e.currentTarget, true)}
						onloadedmetadata={onLoadedMetadata}
						onerror={useOriginal}
						ontimeupdate={onTimeUpdate}
					>
						<track
							kind="captions"
							src={transcriptUrl}
							label={m.set_transcript()}
							default={!!transcriptUrl}
						/>
						{m.player_cannot()}
					</video>
				{/if}
				{#if !isAudio}{@render overlay?.()}{/if}
				{#if activeOverlayImage}
					<div
						class="pointer-events-none absolute inset-0 flex items-center justify-center bg-black/60"
					>
						<img
							src={activeOverlayImage}
							alt={m.note_kind_image()}
							class="max-h-full max-w-full object-contain"
						/>
					</div>
				{/if}
			</div>
			{#if answers[0]}
				{const answer = $derived(answers[0])}
				<div class="mt-2 border-l-4 border-gray-900 py-1 pl-3 font-body" role="status">
					{answer.author ? m.answers_of({ name: answer.author }) : m.answers_one()}
					{#key answer.uuid}
						<AnnotationMedia
							src={answer.src}
							mediaType="audio"
							noteId={answer.uuid}
							autoplay
							onended={nextAnswer}
						/>
					{/key}
					<button class="mt-1 border border-gray-900 px-4 py-2 text-sm" onclick={nextAnswer}>
						{m.answers_skip()}
					</button>
				</div>
			{/if}
			{#if resumedAt !== null}
				<p class="mt-2 font-body text-sm">
					{m.resume_note({ time: clock(resumedAt) })}
					<button class="px-2 py-1 underline" onclick={fromTheStart}>{m.resume_start()}</button>
				</p>
			{/if}
			{#if $showWaveform && soundShape.length}
				<SoundShape
					shape={soundShape}
					duration={$selectedMediaDuration ?? 0}
					position={$playbackPosition}
					parts={noteParts}
					onseek={seek}
				/>
			{/if}
			<div class="mt-2 flex flex-wrap items-center justify-center gap-4">
				<button
					onclick={() => skip(-$playerSkipSeconds[0])}
					class="rounded bg-gray-200 px-3 py-1 text-sm text-gray-700 hover:bg-gray-300"
					aria-label={m.player_back({ seconds: String($playerSkipSeconds[0]) })}
				>
					← {$playerSkipSeconds[0]}s
				</button>
				<button
					onclick={() => skip($playerSkipSeconds[1])}
					class="rounded bg-gray-200 px-3 py-1 text-sm text-gray-700 hover:bg-gray-300"
					aria-label={m.player_forward({ seconds: String($playerSkipSeconds[1]) })}
				>
					{$playerSkipSeconds[1]}s →
				</button>
				<label class="font-body text-sm">
					{m.player_speed()}
					<select bind:value={speed} class="ml-1 border border-gray-400 bg-white px-2 py-1">
						{#each SPEEDS as s (s)}<option value={s}>{s}×</option>{/each}
					</select>
				</label>
			</div>
			<div class="mt-3 flex flex-wrap items-center justify-center gap-2 font-body text-sm">
				{#if loop && loop.to !== null}
					<span role="status">
						{m.repeat_now({ start: clock(loop.from), end: clock(loop.to) })}
					</span>
					<button class="border border-gray-900 px-3 py-2" onclick={() => (loop = null)}>
						{m.repeat_stop()}
					</button>
				{:else}
					<button class="border border-gray-400 px-3 py-2" onclick={markLoop}>
						{loop ? m.repeat_to_here({ start: clock(loop.from) }) : m.repeat_from_here()}
					</button>
				{/if}
			</div>
			{#if cleanUrl}
				<label class="mt-3 flex items-center justify-center gap-2 font-body text-sm">
					<input type="checkbox" bind:checked={clearer} class="h-5 w-5" />
					{m.clean_listen()}
				</label>
			{/if}
			{#if spokenAnswers.length}
				<label class="mt-3 flex items-center justify-center gap-2 font-body text-sm">
					<input type="checkbox" bind:checked={withAnswers} class="h-5 w-5" />
					{m.answers_between({ count: String(spokenAnswers.length) })}
				</label>
			{/if}
			{#if hlsError}
				<p class="mt-2 rounded bg-red-100 px-3 py-2 text-sm text-red-700" role="alert">
					{hlsError}
				</p>
			{/if}
		{/if}
	{:else}
		<video {controls} class="w-full bg-black"><track kind="captions" /></video>
	{/if}
</div>
