<script lang="ts">
	import { goto } from '$app/navigation';
	import { resolve } from '$app/paths';
	import { things } from '#lib/api.ts';
	import type { ShortThing, Thing, ThingKind } from '#lib/api.ts';
	import ThingForm from '#lib/components/ThingForm.svelte';
	import ThingRow from '#lib/components/ThingRow.svelte';
	import * as m from '#lib/i18n/messages.js';
	import { THING_KINDS } from '#lib/thing-kinds.ts';

	/** The dictionary, the objects and the recipes of a collection */
	const { groupId, mayAdd }: { groupId: number; mayAdd: boolean } = $props();

	let all = $state<ShortThing[]>([]);
	let status = $state<'loading' | 'ready' | 'failed'>('loading');
	let word = $state('');
	let kind = $state<ThingKind | ''>('');
	let adding = $state(false);

	async function load(): Promise<void> {
		status = 'loading';
		try {
			all = (await things.list(groupId)).data;
			status = 'ready';
		} catch {
			status = 'failed';
		}
	}
	$effect(() => {
		void load();
	});

	const kinds = $derived(
		(Object.keys(THING_KINDS) as ThingKind[]).filter((k) => all.some((t) => t.kind === k))
	);
	const shown = $derived.by(() => {
		const wanted = word.trim().toLowerCase();
		return all.filter(
			(t) =>
				(!kind || t.kind === kind) &&
				(t.name.toLowerCase().includes(wanted) || t.text.toLowerCase().includes(wanted))
		);
	});
</script>

<section aria-label={m.part_things()} class="font-body">
	{#if mayAdd}
		{#if adding}
			<ThingForm
				{groupId}
				first={kind || 'word'}
				onsaved={(made: Thing) => void goto(resolve(`groups/${groupId}/things/${made.uuid}`))}
				oncancel={() => (adding = false)}
			/>
		{:else}
			<p class="mb-3">{m.thing_what()}</p>
			<button class="btn" onclick={() => (adding = true)}>+ {m.thing_add()}</button>
		{/if}
	{/if}
	{#if status === 'loading'}
		<p class="mt-4">{m.activity_loading()}</p>
	{:else if status === 'failed'}
		<p role="alert" class="mt-4 text-red-700">
			{m.join_failed()}
			<button class="underline" onclick={() => void load()}>{m.activity_again()}</button>
		</p>
	{:else if all.length}
		<input
			type="search"
			bind:value={word}
			aria-label={m.thing_find()}
			placeholder={m.thing_find()}
			class="field mt-4 w-full"
		/>
		{#if kinds.length > 1}
			<div class="mt-3 flex flex-wrap gap-2">
				{#each ['' as const, ...kinds] as k (k)}
					<button
						class={['chip', kind === k && 'bg-gray-900 text-white']}
						aria-pressed={kind === k}
						onclick={() => (kind = k)}
					>
						{k ? THING_KINDS[k].many() : m.thing_all()}
					</button>
				{/each}
			</div>
		{/if}
		<ul class="mt-2">
			{#each shown as thing (thing.uuid)}<ThingRow {thing} />{:else}
				<li class="py-6">{m.search_none()}</li>
			{/each}
		</ul>
	{:else if !adding}<p class="mt-4 text-gray-600">{m.thing_none()}</p>{/if}
</section>
