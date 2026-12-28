<script lang="ts">
	import { onDestroy } from 'svelte';
	import { canKeep } from '#lib/kept-lock.ts';
	import { keepCollection, keptCollection, removeKept, sizeOf } from '#lib/keep.ts';
	import type { Kept } from '#lib/keep.ts';
	import { dateLocale } from '#lib/stores.ts';
	import * as m from '#lib/i18n/messages.js';

	/** open: a person can see the panel. Only then is the size worth its many questions. */
	const { groupId, open }: { groupId: number; open: boolean } = $props();

	let kept = $state<Kept | null>(null);
	let size = $state<number | null>(null);
	let counting = $state(false);
	let progress = $state<{ done: number; of: number } | null>(null);
	let failed = $state(false);
	let stop: AbortController | null = null;

	async function look(): Promise<void> {
		kept = await keptCollection(groupId);
		if (kept || size !== null || counting) return;
		counting = true;
		size = await sizeOf(groupId).catch(() => null);
		counting = false;
	}
	$effect(() => {
		if (open && canKeep()) void look();
	});
	onDestroy(() => stop?.abort());

	async function keep(): Promise<void> {
		stop = new AbortController();
		const { signal } = stop;
		failed = false;
		progress = { done: 0, of: 0 };
		try {
			await keepCollection(groupId, signal, (done, of) => (progress = { done, of }));
		} catch {
			failed = !signal.aborted;
		}
		kept = await keptCollection(groupId);
		progress = null;
	}

	async function remove(): Promise<void> {
		await removeKept(groupId);
		await look();
	}

	const inWords = (bytes: number): string =>
		new Intl.NumberFormat($dateLocale, {
			style: 'unit',
			unit: 'megabyte',
			maximumFractionDigits: bytes < 10_000_000 ? 1 : 0
		}).format(bytes / 1_000_000);
	const plain = 'border border-gray-900 px-4 py-2 hover:bg-gray-100';
</script>

{#if canKeep()}
	<section class="mt-4 font-body" aria-label={m.keep_button()}>
		{#if progress}
			<p role="status">
				{m.keep_progress({ done: String(progress.done), total: String(progress.of) })}
			</p>
			<progress class="my-2 block w-full max-w-sm" max={progress.of || 1} value={progress.done}
			></progress>
			<button class={plain} onclick={() => stop?.abort()}>{m.keep_stop()}</button>
		{:else if kept}
			<p>
				{kept.complete
					? `✓ ${m.keep_done({ size: inWords(kept.bytes), date: new Date(kept.at).toLocaleDateString($dateLocale, { dateStyle: 'medium' }) })}`
					: m.keep_half()}
				{m.keep_shared()}
			</p>
			<div class="mt-2 flex flex-wrap gap-3">
				<button class={plain} onclick={() => void keep()}>
					{kept.complete ? m.keep_update() : m.keep_go_on()}
				</button>
				<button class="px-2 py-2 underline" onclick={() => void remove()}>{m.keep_remove()}</button>
			</div>
		{:else if size}
			<button class={plain} onclick={() => void keep()}>{m.keep_button()}</button>
			<p class="mt-1 text-sm text-gray-700">{m.keep_size({ size: inWords(size) })}</p>
		{:else if counting}
			<p class="text-gray-600">{m.activity_loading()}</p>
		{/if}
		{#if failed}<p role="alert" class="mt-2 text-red-700">{m.keep_failed()}</p>{/if}
	</section>
{/if}
