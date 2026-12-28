<script lang="ts">
	import { tick } from 'svelte';
	import type { Snippet } from 'svelte';
	import * as m from '#lib/i18n/messages.js';

	/** The picture of the map, which a person can make larger and move with a finger */
	const {
		src,
		children,
		onpoint
	}: { src: string; children: Snippet; onpoint?: (x: number, y: number) => void } = $props();

	let zoom = $state(1);
	// Before the picture is there, a touch would land on a place that nobody saw
	let shown = $state(false);
	let failed = $state(false);
	let frame = $state<HTMLElement | null>(null);

	function point(e: MouseEvent): void {
		const box = (e.currentTarget as HTMLElement).getBoundingClientRect();
		const inside = (n: number) => Math.round(Math.min(100, Math.max(0, n)) * 10) / 10;
		onpoint?.(
			inside(((e.clientX - box.left) / box.width) * 100),
			inside(((e.clientY - box.top) / box.height) * 100)
		);
	}

	/** What was in the middle stays in the middle */
	async function change(times: number): Promise<void> {
		const f = frame;
		if (!f) return;
		const x = (f.scrollLeft + f.clientWidth / 2) / f.scrollWidth;
		const y = (f.scrollTop + f.clientHeight / 2) / f.scrollHeight;
		zoom *= times;
		await tick();
		f.scrollTo(x * f.scrollWidth - f.clientWidth / 2, y * f.scrollHeight - f.clientHeight / 2);
	}
	const button =
		'h-11 w-11 border border-gray-900 bg-white text-xl text-gray-900 disabled:opacity-30';
</script>

{#if failed}<p role="alert" class="text-red-700">{m.map_failed()}</p>{:else}
	{#if shown}
		<div class="mb-2 flex justify-end gap-1">
			<button
				type="button"
				class={button}
				aria-label={m.map_smaller()}
				disabled={zoom === 1}
				onclick={() => void change(0.5)}
			>
				−
			</button>
			<button
				type="button"
				class={button}
				aria-label={m.map_larger()}
				disabled={zoom === 4}
				onclick={() => void change(2)}
			>
				+
			</button>
		</div>
	{:else}<p class="text-gray-600">{m.activity_loading()}</p>{/if}
	<div bind:this={frame} class="max-h-[75vh] overflow-auto border border-gray-300 bg-white">
		<div class="relative" style="width:{zoom * 100}%">
			<img
				{src}
				alt={m.map_title()}
				class="block w-full"
				draggable="false"
				onload={() => (shown = true)}
				onerror={() => (failed = true)}
			/>
			{#if shown}
				{#if onpoint}<button
						type="button"
						class="absolute inset-0 cursor-crosshair"
						aria-label={m.place_touch()}
						onclick={point}
					></button>{/if}
				{@render children()}
			{/if}
		</div>
	</div>
{/if}
