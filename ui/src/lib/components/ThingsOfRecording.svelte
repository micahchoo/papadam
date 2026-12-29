<script lang="ts">
	import { things } from '#lib/api.ts';
	import type { ShortThing } from '#lib/api.ts';
	import ThingRow from '#lib/components/ThingRow.svelte';
	import * as m from '#lib/i18n/messages.js';

	const { uuid }: { uuid: string } = $props();
	let found = $state<ShortThing[]>([]);
	// Without $derived it asks again for each new object of the same recording
	const id = $derived(uuid);
	$effect(() => {
		// Extra information: without it the page is complete
		things.ofRecording(id).then(
			({ data }) => (found = data),
			() => undefined
		);
	});
</script>

{#if found.length}
	<section class="mt-6">
		<h2>{m.thing_of_recording()}</h2>
		<ul>
			{#each found as thing (thing.uuid)}<ThingRow {thing} />{/each}
		</ul>
	</section>
{/if}
