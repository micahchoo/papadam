<script lang="ts">
	import type { MediaStore } from '#lib/api.ts';
	import Cover from '#lib/components/Cover.svelte';
	import { COLOURS, markOf } from '#lib/mark.ts';

	/** The face of a recording: its photo, or the shape of its own sound in the colour of its
	 * collection. The name stands beside it, so it needs no words. */
	const { recording: r, class: look = '' }: { recording: MediaStore; class?: string } = $props();

	const BARS = 9;
	const bars = $derived.by(() => {
		// A copy that a phone kept long ago has no shape
		const shape = r.sound_shape as number[] | undefined;
		if (!shape?.length) return [30, 60, 45, 80, 55, 90, 40, 65, 35];
		const part = shape.length / BARS;
		return Array.from({ length: BARS }, (_, i) =>
			Math.max(12, ...shape.slice(Math.floor(i * part), Math.ceil((i + 1) * part)))
		);
	});
</script>

{#if r.cover}
	<Cover src={r.cover_small ?? r.cover} class={look} />
{:else}
	<span
		class="flex items-center justify-center {look}"
		style="background-color: {COLOURS[markOf(r.group).colour]}"
		aria-hidden="true"
	>
		<svg viewBox="0 0 90 100" class="h-3/5 w-3/5">
			{#each bars as height, i}
				<rect x={i * 10 + 2} y={50 - height / 2} width="6" {height} rx="3" fill="white" />
			{/each}
		</svg>
	</span>
{/if}
