<script lang="ts">
	import { onMount } from 'svelte';
	import { resolve } from '$app/paths';
	import { archive } from '#lib/api.ts';
	import { attachHls } from '#lib/hls.ts';
	import type { HlsHandle } from '#lib/hls.ts';
	import { keptFile } from '#lib/keep.ts';
	import { canKeep } from '#lib/kept-lock.ts';
	import { closeQueue, queue, step } from '#lib/queue.ts';
	import type { Track } from '#lib/queue.ts';
	import * as m from '#lib/i18n/messages.js';

	let el = $state<HTMLAudioElement | null>(null);
	let failed = $state(false);
	let handle: HlsHandle | null = null;
	let release = (): void => undefined;
	let latest = 0;
	const nothing = (): void => undefined;
	/** What to do when the address that plays now does not work */
	let onFailure = nothing;

	const track = $derived($queue?.tracks[$queue.at]);

	function letGo(): void {
		onFailure = nothing;
		handle?.destroy();
		handle = null;
		release();
		release = () => undefined;
	}

	/**
	 * The address of a file expires, so it is asked for when its turn comes. Only what the
	 * page before gave is tried first, and new addresses are asked for when it fails.
	 */
	async function load(
		next: Track,
		from: number,
		player: HTMLAudioElement,
		given: Track['file'] | null = next.file
	): Promise<void> {
		latest += 1;
		const mark = latest;
		letGo();
		failed = false;
		const kept = canKeep() ? await keptFile(next.uuid).catch(() => null) : null;
		if (kept) release = () => URL.revokeObjectURL(kept);
		try {
			const found = kept ? null : (given ?? (await archive.get(next.uuid)).data);
			if (mark !== latest) return;
			const original = found?.upload ?? '';
			const start = (address: string): void => {
				handle?.destroy();
				onFailure = () => {
					// The stream and the element can both tell of one failure
					onFailure = nothing;
					if (given && !kept) void load(next, player.currentTime || from, player, null);
					else if (address === original || !original) failed = true;
					else start(original);
				};
				handle = attachHls(player, address, 0, () => onFailure());

				if (from)
					player.addEventListener(
						'loadedmetadata',
						() => {
							// Not for the address that came after this one
							if (mark === latest) player.currentTime = from;
						},
						{ once: true }
					);

				// Refused without a touch: the person can press play
				void Promise.resolve(player.play()).catch(() => undefined);
			};
			start(kept ?? (found?.stream_url || original));
		} catch {
			if (mark === latest) failed = true;
		}
	}

	$effect(() => {
		if (track && el) void load(track, $queue?.from ?? 0, el);
		return () => {
			latest += 1;
			letGo();
		};
	});

	// Two voices at the same time help nobody
	onMount(() => {
		const other = (e: Event): void => {
			if (e.target !== el) el?.pause();
			else
				document
					.querySelectorAll<HTMLMediaElement>('audio, video')
					.forEach((x) => x !== el && x.pause());
		};
		document.addEventListener('play', other, true);
		return () => document.removeEventListener('play', other, true);
	});
</script>

{#if track && $queue}
	<section
		aria-label={m.queue_label()}
		class="fixed inset-x-0 bottom-16 z-30 border-t border-line bg-surface p-2 font-body md:bottom-0 print:hidden"
	>
		<div class="mx-auto flex max-w-3xl flex-wrap items-center gap-x-3 gap-y-1">
			<a
				href={resolve(`groups/${track.group}/media/${track.uuid}`)}
				class="min-w-0 flex-1 truncate font-bold underline"
			>
				{track.name}
			</a>
			{#if $queue.tracks.length > 1}
				<span class="text-sm tabular-nums">{$queue.at + 1} / {$queue.tracks.length}</span>
				<button
					class="btn"
					disabled={$queue.at === 0}
					aria-label={m.queue_before()}
					onclick={() => step(-1)}
				>
					⏮
				</button>
				<button class="btn" aria-label={m.queue_next()} onclick={() => step(1)}> ⏭ </button>
			{/if}
			<button class="btn" aria-label={m.queue_close()} onclick={closeQueue}> ✕ </button>
			<audio
				bind:this={el}
				controls
				class="h-10 w-full"
				onended={() => step(1)}
				onerror={() => onFailure()}
			></audio>
			{#if failed}<p role="alert" class="w-full text-red-700">{m.queue_failed()}</p>{/if}
		</div>
	</section>
	<!-- The end of the page stays free above the player -->
	<div class="h-32 bg-surface print:hidden"></div>
{/if}
