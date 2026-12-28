<script lang="ts">
	import { archive } from '#lib/api.ts';
	import type { MediaStore } from '#lib/api.ts';
	import RecordingRow from '#lib/components/RecordingRow.svelte';
	import { resolve } from '$app/paths';
	import * as m from '#lib/i18n/messages.js';

	const { uuid }: { uuid: string } = $props();
	const loading = $derived(
		archive.similar(uuid).then(
			({ data }) => data,
			(): MediaStore[] => []
		)
	);
</script>

{#await loading then similar}
	{#if similar.length}
		<section class="mt-8 border-t-2 border-gray-900 pt-4">
			<h2 class="font-heading text-xl font-bold">{m.similar_title()}</h2>
			<ul class="divide-y divide-gray-300">
				{#each similar as r (r.uuid)}<RecordingRow
						recording={r}
						href={resolve(`groups/${r.group.id}/media/${r.uuid}`)}
					/>
				{/each}
			</ul>
		</section>
	{/if}
{/await}
