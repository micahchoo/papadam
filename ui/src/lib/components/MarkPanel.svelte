<script lang="ts">
	import { groups } from '#lib/api.ts';
	import type { Group } from '#lib/api.ts';
	import PictureGrid from '#lib/components/PictureGrid.svelte';
	import { COLOURS, markOf, SHAPES, shapes } from '#lib/mark.ts';
	import type { GroupMark } from '#lib/mark.ts';
	import * as m from '#lib/i18n/messages.js';

	const { group, onchange }: { group: Group; onchange: (group: Group) => void } = $props();

	const mark = $derived(markOf(group));
	let busy = $state(false);
	let failed = $state(false);

	async function choose(change: Partial<GroupMark>): Promise<void> {
		busy = true;
		failed = false;
		try {
			onchange((await groups.setMark(group.id, { ...mark, ...change })).data);
		} catch {
			failed = true;
		} finally {
			busy = false;
		}
	}
	const frame = (on: boolean): string =>
		`h-12 w-12 border-4 ${on ? 'border-gray-900' : 'border-transparent'}`;
</script>

<details class="my-4 font-body">
	<summary class="cursor-pointer">{m.mark_title()}</summary>
	<fieldset class="mt-2" disabled={busy}>
		<legend class="text-sm text-gray-600">{m.mark_note()}</legend>
		<div class="mt-2 flex flex-wrap gap-1">
			{#each COLOURS as colour, n (colour)}
				<button
					type="button"
					class={frame(n === mark.colour)}
					style="background-color: {colour}"
					aria-label={m.mark_colour({ number: String(n + 1) })}
					aria-pressed={n === mark.colour}
					onclick={() => void choose({ colour: n })}
				></button>
			{/each}
		</div>
		<div class="mt-2 flex flex-wrap gap-1">
			{#each shapes as shape (shape)}
				<button
					type="button"
					class="{frame(shape === mark.shape)} p-1"
					aria-label={SHAPES[shape].name()}
					aria-pressed={shape === mark.shape}
					onclick={() => void choose({ shape })}
				>
					<svg viewBox="0 0 100 100" aria-hidden="true">
						<path d={SHAPES[shape].path} fill="currentColor" />
					</svg>
				</button>
			{/each}
		</div>
		<PictureGrid chosen={mark.picture} onchoose={(picture: string) => void choose({ picture })} />
		{#if failed}<p role="alert" class="text-red-700">{m.join_failed()}</p>{/if}
	</fieldset>
</details>
