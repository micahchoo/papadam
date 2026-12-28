<script lang="ts">
	import { COLOURS, markOf, SHAPES } from '#lib/mark.ts';
	import type { GroupMark } from '#lib/mark.ts';

	/** The name of the collection stands beside it, so it needs no words. */
	const {
		group,
		class: look = ''
	}: { group: { id: number; mark?: Partial<GroupMark> }; class?: string } = $props();
	const mark = $derived(markOf(group));
</script>

<span
	class="flex items-center justify-center {look}"
	style="background-color: {COLOURS[mark.colour]}"
	aria-hidden="true"
>
	<svg viewBox="0 0 100 100" class="h-4/5 w-4/5">
		<path d={SHAPES[mark.shape].path} fill="white" />
		{#if mark.picture}<text
				x="50"
				y={mark.shape === 'triangle' ? 66 : 53}
				font-size="40"
				text-anchor="middle"
				dominant-baseline="central"
			>
				{mark.picture}
			</text>{/if}
	</svg>
</span>
