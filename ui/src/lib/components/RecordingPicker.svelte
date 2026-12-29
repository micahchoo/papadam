<script lang="ts">
	import { archive } from '#lib/api.ts';
	import type { MediaStore } from '#lib/api.ts';
	import RecordingRow from '#lib/components/RecordingRow.svelte';
	import * as m from '#lib/i18n/messages.js';

	/** Choose a recording by its name. Before a search it shows what is like the one we have. */
	const {
		label,
		like = '',
		fits = () => true,
		onchoose
	}: {
		label: string;
		like?: string;
		fits?: (recording: MediaStore) => boolean;
		onchoose: (recording: MediaStore) => void;
	} = $props();

	const id = $props.id();
	let word = $state('');
	let choices = $state<MediaStore[]>([]);
	let searched = $state(false);
	let failed = $state(false);
	let asked = 0;
	const good = (list: MediaStore[]): MediaStore[] => list.filter((r) => r.uuid !== like && fits(r));

	$effect(() => {
		if (!like) return;
		searched = false;
		archive.similar(like).then(
			({ data }) => {
				if (!searched) choices = good(data);
			},
			() => undefined
		);
	});

	async function find(e: SubmitEvent): Promise<void> {
		e.preventDefault();
		if (!word.trim()) return;
		failed = false;
		const turn = ++asked;
		try {
			const { data } = await archive.list({ search: word.trim() });
			// A slow answer to an earlier search must not replace a newer one
			if (turn !== asked) return;
			choices = good(data.results);
			searched = true;
		} catch {
			if (turn === asked) failed = true;
		}
	}
</script>

<form role="search" class="font-body" onsubmit={(e: SubmitEvent) => void find(e)}>
	<label for={id}>{label}</label>
	<div class="mt-1 flex gap-2">
		<input {id} type="search" bind:value={word} class="field min-w-0 flex-1" />
		<button class="btn">{m.search_go()}</button>
	</div>
</form>
{#if failed}<p role="alert" class="mt-3 text-red-700">{m.search_failed()}</p>{/if}
{#if searched && choices.length === 0}<p role="status" class="mt-3">{m.search_none()}</p>{/if}
{#if !searched && choices.length}<h2 class="mt-6">{m.similar_title()}</h2>{/if}
<ul class="divide-y divide-line">
	{#each choices as r (r.uuid)}<RecordingRow recording={r} onchoose={() => onchoose(r)} />{/each}
</ul>
