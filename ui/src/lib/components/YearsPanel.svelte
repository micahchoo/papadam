<script lang="ts">
	import { resolve } from '$app/paths';
	import { groups } from '#lib/api.ts';
	import type { Year } from '#lib/api.ts';
	import * as m from '#lib/i18n/messages.js';

	const { groupId }: { groupId: number } = $props();

	let years = $state<Year[] | null>(null);
	let failed = $state(false);
	const most = $derived(Math.max(1, ...(years ?? []).map((y) => y.count)));

	async function load(): Promise<void> {
		failed = false;
		try {
			years = (await groups.years(groupId)).data;
		} catch {
			failed = true;
		}
	}

	const of = (year: string): string =>
		resolve(`search?${new URLSearchParams({ year, in: String(groupId) }).toString()}`);
</script>

<details
	class="mt-4 font-body"
	ontoggle={(e: Event) => {
		if ((e.currentTarget as HTMLDetailsElement).open && !years) void load();
	}}
>
	<summary class="cursor-pointer">{m.years_title()}</summary>
	{#if failed}
		<p role="alert" class="mt-3 text-red-700">
			{m.years_failed()}
			<button class="underline" onclick={() => void load()}>{m.activity_again()}</button>
		</p>
	{:else if !years}
		<p class="mt-3 text-gray-600">{m.activity_loading()}</p>
	{:else}
		<ol class="mt-3 flex items-end overflow-x-auto border-b-2 border-gray-900">
			{#each years as y, i (y.year)}
				{const gap = $derived(i > 0 ? Number(y.year) - Number(years[i - 1]?.year) : 1)}
				{#if gap > 1}<li aria-hidden="true" class="px-1 text-gray-500">…</li>{/if}
				<li>
					<a
						href={of(y.year)}
						aria-label={m.years_go({ year: y.year, count: y.count })}
						class="flex min-w-14 flex-col items-center px-1 hover:bg-gray-100"
					>
						<span class="text-sm text-gray-600">{y.count}</span>
						<span
							class="w-8 bg-brand-primary"
							style:height="{4 + Math.round((60 * y.count) / most)}px"
						></span>
						<span class="py-1 tabular-nums">{y.year}</span>
					</a>
				</li>
			{/each}
		</ol>
		<p class="mt-1 text-sm text-gray-600">{m.years_note()}</p>
	{/if}
</details>
