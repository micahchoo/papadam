<script lang="ts">
	import * as m from '#lib/i18n/messages.js';
	import { flushSync, onDestroy } from 'svelte';
	import { keptFile } from '#lib/keep.ts';
	import { attachHls } from '#lib/hls.ts';
	import type { HlsHandle } from '#lib/hls.ts';

	interface Props {
		src: string;
		mediaType: 'audio' | 'video';
		/** Whose voice or what it is: a page can have thirty of these */
		name?: string;
		/** The uuid of the note, to find the copy on this device */
		noteId?: string;
		/** HLS startLevel: -1 = auto, 0 = lowest, Infinity = highest. */
		hlsStartLevel?: number;
		autoplay?: boolean;
		onended?: () => void;
	}

	const {
		src,
		mediaType,
		name = '',
		noteId = '',
		hlsStartLevel = -1,
		autoplay = false,
		onended
	}: Props = $props();

	// A page with thirty notes would fetch many megabytes that nobody hears
	// svelte-ignore state_referenced_locally
	let wanted = $state(autoplay);
	const about = $derived(name && `: ${name}`);
	const press = $derived(mediaType === 'audio' ? m.guide_play() : m.play_start());
	let mediaEl = $state<HTMLMediaElement | null>(null);
	let hlsHandle: HlsHandle | null = null;

	function listen(): void {
		flushSync(() => (wanted = true));
		// Else the focus is lost with the button
		mediaEl?.focus();
		// An iPhone lets it sound only when play() is part of the touch
		void Promise.resolve(mediaEl?.play()).catch(() => undefined);
	}

	// The copy on this device is only for a time without a network: notes are small
	let kept = $state('');
	let playOn = false;
	async function useKept(): Promise<void> {
		if (kept) return;
		const found = (await keptFile(noteId, src)) ?? '';
		// Another source stops the player, but the person has pressed play already
		playOn = mediaEl?.paused === false;
		kept = found;
	}
	onDestroy(() => {
		if (kept) URL.revokeObjectURL(kept);
	});

	$effect(() => {
		if (mediaEl && src) {
			hlsHandle?.destroy();
			hlsHandle = attachHls(mediaEl, kept || src, hlsStartLevel, () => void useKept());
			if (kept && playOn) void mediaEl.play().catch(() => undefined);
		}
		return () => {
			hlsHandle?.destroy();
			hlsHandle = null;
		};
	});

	onDestroy(() => {
		hlsHandle?.destroy();
	});
</script>

{#if !wanted}
	<button type="button" class="btn mt-2" aria-label="{press}{about}" onclick={listen}>
		▶ {press}
	</button>
{:else if mediaType === 'audio'}
	<!-- svelte-ignore a11y_autoplay (only after the person asks to hear it) -->
	<audio
		bind:this={mediaEl}
		onerror={() => void useKept()}
		autoplay
		{onended}
		controls
		tabindex="0"
		aria-label="{m.note_kind_audio()}{about}"
		class="mt-2 w-full"
	>
		{m.player_cannot()}
	</audio>
{:else}
	<!-- svelte-ignore a11y_autoplay (only after the person asks to hear it) -->
	<video
		bind:this={mediaEl}
		onerror={() => void useKept()}
		autoplay
		{onended}
		controls
		tabindex="0"
		aria-label="{m.note_kind_video()}{about}"
		class="mt-2 w-full bg-black"
	>
		<track kind="captions" />
		{m.player_cannot()}
	</video>
{/if}
