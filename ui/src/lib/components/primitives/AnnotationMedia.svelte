<script lang="ts">
	import * as m from '$lib/i18n/messages';
	import { onDestroy } from 'svelte';
	import { keptFile } from '$lib/keep';
	import { attachHls } from '$lib/hls';
	import type { HlsHandle } from '$lib/hls';

	interface Props {
		src: string;
		mediaType: 'audio' | 'video';
		/** The uuid of the note, to find the copy on this device */
		noteId?: string;
		/** HLS startLevel: -1 = auto, 0 = lowest, Infinity = highest. */
		hlsStartLevel?: number;
		autoplay?: boolean;
		onended?: () => void;
	}

	const { src, mediaType, noteId = '', hlsStartLevel = -1, autoplay = false, onended }: Props = $props();

	let mediaEl = $state<HTMLMediaElement | null>(null);
	let hlsHandle: HlsHandle | null = null;

	// The copy on this device is only for a time without a network: notes are small
	let kept = $state('');
	async function useKept(): Promise<void> {
		if (!kept) kept = (await keptFile(noteId)) ?? '';
	}
	onDestroy(() => {
		if (kept) URL.revokeObjectURL(kept);
	});

	$effect(() => {
		if (mediaEl && src) {
			hlsHandle?.destroy();
			hlsHandle = attachHls(mediaEl, kept || src, hlsStartLevel);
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

{#if mediaType === 'audio'}
	<audio bind:this={mediaEl} onerror={() => void useKept()} {autoplay} {onended} controls class="mt-2 w-full">
		{m.player_cannot()}
	</audio>
{:else}
	<video bind:this={mediaEl} onerror={() => void useKept()} {autoplay} {onended} controls class="mt-2 w-full bg-black">
		<track kind="captions" />
		{m.player_cannot()}
	</video>
{/if}
