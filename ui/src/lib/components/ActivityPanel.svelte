<script lang="ts">
	import type { DailyStat } from '#lib/api.ts';
	import * as m from '#lib/i18n/messages.js';
	import ActivityChart from './ActivityChart.svelte';

	interface Props {
		title: string;
		/** One chart for each. Nothing is asked of the server until the panel opens. */
		sources: { label: string; load: () => Promise<{ data: DailyStat[] }> }[];
	}
	const { title, sources }: Props = $props();

	let loading = $state<Promise<{ label: string; rows: DailyStat[] }[]> | null>(null);

	function load(): void {
		loading = Promise.all(
			sources.map(async (s) => ({ label: s.label, rows: (await s.load()).data }))
		);
	}
</script>

<details
	class="mt-4 font-body"
	ontoggle={(e: Event) => {
		if ((e.currentTarget as HTMLDetailsElement).open && !loading) load();
	}}
>
	<summary class="cursor-pointer">{title}</summary>
	{#if loading}
		{#await loading}
			<p class="mt-3 text-gray-600">{m.activity_loading()}</p>
		{:then charts}
			<div class="mt-4 grid gap-x-10 gap-y-8 md:grid-cols-2">
				{#each charts as chart (chart.label)}<ActivityChart {...chart} />{/each}
			</div>
		{:catch}
			<p role="alert" class="mt-3 text-red-700">
				{m.activity_failed()} <button class="underline" onclick={load}>{m.activity_again()}</button>
			</p>
		{/await}
	{/if}
</details>
