<script lang="ts">
	import { onMount } from 'svelte';
	import { favourites } from '#lib/api.ts';
	import * as m from '#lib/i18n/messages.js';

	const { uuid }: { uuid: string } = $props();

	/** null: not known yet, so there is no button that could lie */
	let chosen = $state<boolean | null>(null);
	let failed = $state(false);

	onMount(async () => {
		chosen = await favourites.has(uuid).then(
			(r) => r.data.chosen,
			() => null
		);
	});

	async function change(): Promise<void> {
		const next = !chosen;
		failed = false;
		try {
			await (next ? favourites.add(uuid) : favourites.remove(uuid));
			chosen = next;
		} catch {
			failed = true;
		}
	}
</script>

{#if chosen !== null}
	<button
		class="mt-2 border border-gray-900 px-4 py-2 font-body text-sm"
		aria-pressed={chosen}
		onclick={() => void change()}
	>
		{chosen ? '★' : '☆'}
		{chosen ? m.favourite_is() : m.favourite_add()}
	</button>
	{#if failed}<p role="alert" class="font-body text-sm text-red-700">{m.join_failed()}</p>{/if}
{/if}
