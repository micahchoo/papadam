<script lang="ts">
	import { onDestroy, onMount, untrack } from 'svelte';
	import { resolve } from '$app/paths';
	import type { MediaStore } from '#lib/api.ts';
	import Mark from '#lib/components/Mark.svelte';
	import QrCode from '#lib/components/QrCode.svelte';
	import { attachHls } from '#lib/hls.ts';
	import * as m from '#lib/i18n/messages.js';

	/** Plays what it gets, one after the other, for ever. Nobody stands beside it. */
	const {
		recordings,
		onclose,
		onturn = () => undefined
	}: { recordings: MediaStore[]; onclose: () => void; onturn?: () => void } = $props();

	const PICTURE_MS = 12_000;
	/** Also keeps a server that is away from getting a request each moment */
	const PAUSE_MS = 2_000;
	/** A stream that hangs must not end the evening */
	const STUCK_MS = 30_000;

	/** Counts on, so that one recording alone also begins again */
	let turn = $state(0);
	/** A new list counts from the next turn on: what plays keeps its sound, name and code */
	const now = $derived.by(() => {
		const at = turn;
		return untrack(() => recordings[at % recordings.length]);
	});
	const kind = $derived(now?.file_extension.split('/')[0]);

	let timer: ReturnType<typeof setTimeout> | undefined;
	function nextIn(ms: number): void {
		clearTimeout(timer);
		timer = setTimeout(() => {
			turn++;
			onturn();
		}, ms);
	}

	function plays(node: HTMLMediaElement): (() => void) | undefined {
		// A new list must not start again what plays now
		const recording = untrack(() => now);
		if (!recording) return;
		const player = attachHls(node, recording.stream_url || (recording.upload ?? ''), -1);
		nextIn(STUCK_MS);
		node.play().catch(() => {
			// "onerror" or the time for a stuck one goes on
		});
		return () => player.destroy();
	}

	let lock: WakeLockSentinel | null = null;
	async function stayAwake(): Promise<void> {
		// The browser takes it back each time the window is hidden
		if (document.visibilityState === 'visible')
			lock = (await navigator.wakeLock?.request('screen').catch(() => null)) ?? null;
	}
	onMount(() => void stayAwake());
	onDestroy(() => {
		clearTimeout(timer);
		void lock?.release();
	});
</script>

<svelte:document onvisibilitychange={() => void stayAwake()}></svelte:document>
<svelte:window
	onkeydown={(e: KeyboardEvent) => {
		if (e.key === 'Escape') onclose();
	}}
/>

<!-- The whole screen is the button to end it -->
<button
	type="button"
	aria-label={m.screen_leave()}
	class="fixed inset-0 z-[60] cursor-none bg-black text-left font-body text-white"
	onclick={onclose}
>
	{#if now}
		{#key turn}
			{#if kind === 'video'}
				<video
					{@attach plays}
					playsinline
					class="absolute inset-0 h-full w-full object-contain"
					onplaying={() => clearTimeout(timer)}
					onwaiting={() => nextIn(STUCK_MS)}
					onended={() => nextIn(PAUSE_MS)}
					onerror={() => nextIn(PAUSE_MS)}
				></video>
			{:else if kind === 'image'}
				<img
					src={now.upload}
					alt={now.name}
					class="absolute inset-0 h-full w-full object-contain"
					onload={() => nextIn(PICTURE_MS)}
					onerror={() => nextIn(PAUSE_MS)}
				/>
			{:else}
				{#if now.cover}<img
						src={now.cover}
						alt=""
						class="absolute inset-0 h-full w-full object-contain"
					/>
				{:else}<Mark group={now.group} class="absolute inset-0 m-auto h-[50vmin] w-[50vmin]" />{/if}
				<audio
					{@attach plays}
					onplaying={() => clearTimeout(timer)}
					onwaiting={() => nextIn(STUCK_MS)}
					onended={() => nextIn(PAUSE_MS)}
					onerror={() => nextIn(PAUSE_MS)}
				></audio>
			{/if}
		{/key}
		<span
			class="absolute inset-x-0 bottom-0 flex items-end justify-between gap-6 bg-gradient-to-t from-black to-transparent p-6 pt-24"
		>
			<span class="min-w-0">
				<span
					class="block break-words font-heading text-[clamp(1.5rem,4vw,4rem)] font-bold leading-tight"
				>
					{now.name}
				</span>
				{#if now.speaker}<span class="block text-[clamp(1rem,2vw,2rem)]">{now.speaker}</span>{/if}
			</span>
			<span class="w-[clamp(5rem,12vw,11rem)] shrink-0 text-center text-xs">
				<QrCode
					text="{window.location.origin}{resolve('')}groups/{now.group.id}/media/{now.uuid}"
					label={m.labels_code({ name: now.name })}
				/>
				<span class="mt-1 block">{m.screen_scan()}</span>
			</span>
		</span>
	{/if}
</button>
