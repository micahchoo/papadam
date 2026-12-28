<script lang="ts">
	import { onMount } from 'svelte';
	import { resolve } from '$app/paths';
	import { page } from '$app/state';
	import { groups } from '#lib/api.ts';
	import type { OwnMap } from '#lib/api.ts';
	import MapPicture from '#lib/components/MapPicture.svelte';
	import * as m from '#lib/i18n/messages.js';
	import { byName, spotsOf } from '#lib/map-spots.ts';
	import type { MapSpot, Placed } from '#lib/map-spots.ts';
	import { canChange } from '#lib/stores.ts';

	const groupId = $derived(Number(page.params['id'] ?? 0));

	let map = $state<OwnMap | null>(null);
	// Raw: it is compared with the spots themselves
	let chosen = $state.raw<MapSpot | null>(null);
	let failed = $state(false);
	let notStored = $state(false);
	let busy = $state(false);

	const spots = $derived(spotsOf(map?.recordings ?? []));

	onMount(async () => {
		try {
			map = (await groups.map(groupId)).data;
			// From the page of a recording
			const wanted = page.url.searchParams.get('at');
			chosen = spots.find((s) => s.recordings.some((r) => r.uuid === wanted)) ?? null;
		} catch {
			failed = true;
		}
	});

	async function change(action: () => Promise<{ data: OwnMap }>): Promise<void> {
		busy = true;
		notStored = false;
		try {
			map = (await action()).data;
			chosen = null;
		} catch {
			notStored = true;
		} finally {
			busy = false;
		}
	}
	function choose(e: Event): void {
		const input = e.currentTarget as HTMLInputElement;
		const file = input.files?.[0];
		input.value = '';
		if (file) void change(() => groups.setMap(groupId, file));
	}
	const nameOf = (s: MapSpot): string =>
		[...new Set(s.recordings.map((r) => r.place || r.name))].join(', ');
</script>

{#snippet list(recordings: Placed[])}
	<ul>
		{#each recordings as r (r.uuid)}
			<li>
				<a
					href={resolve(`groups/${groupId}/media/${r.uuid}`)}
					class="block break-words py-2 underline"
				>
					▶ {r.name}{r.speaker ? ` · ${r.speaker}` : ''}
				</a>
			</li>
		{/each}
	</ul>
{/snippet}

<svelte:head><title>{m.map_title()}</title></svelte:head>

<div class="mx-auto max-w-5xl px-4 py-6 font-body">
	<a href={resolve(`groups/${groupId}`)} class="text-sm underline">&larr; {m.back_button()}</a>

	<h1 class="mb-4 mt-2 font-heading text-3xl font-bold tracking-tight">{m.map_title()}</h1>

	{#if failed}
		<p role="alert" class="text-red-700">{m.map_failed()}</p>
	{:else if !map}
		<p class="text-gray-600">{m.activity_loading()}</p>
	{:else}
		{#if map.picture}
			<MapPicture src={map.picture}>
				{#each spots as spot (spot.recordings[0]?.uuid)}
					<button
						type="button"
						class="absolute flex h-11 w-11 -translate-x-1/2 -translate-y-1/2 items-center justify-center rounded-full border-4 border-white font-bold text-white shadow {spot ===
						chosen
							? 'bg-gray-900'
							: 'bg-red-700'}"
						style="left:{spot.x}%;top:{spot.y}%"
						aria-label={nameOf(spot)}
						aria-pressed={spot === chosen}
						onclick={() => (chosen = spot === chosen ? null : spot)}
					>
						{spot.recordings.length}
					</button>
				{/each}
			</MapPicture>
			<div aria-live="polite">
				{#if chosen}
					<section class="mt-4 rounded-card border border-line bg-white p-4">
						<h2 class="font-heading text-xl font-bold">{nameOf(chosen)}</h2>
						{@render list(chosen.recordings)}
					</section>
				{/if}
			</div>
		{:else}<p>{m.map_none()}</p>{/if}

		{#if $canChange(groupId, null)}
			<div class="my-4">
				{#if !map.picture}<p class="mb-2">{m.map_note()}</p>{/if}
				<label
					class="inline-block cursor-pointer border border-gray-900 px-4 py-3 focus-within:ring {busy
						? 'opacity-50'
						: ''}"
				>
					{map.picture ? m.map_change() : m.map_add()}
					<input type="file" accept="image/*" class="sr-only" disabled={busy} onchange={choose} />
				</label>
				{#if map.picture}<button
						disabled={busy}
						class="ml-3 py-2 text-red-700 underline"
						onclick={() => void change(() => groups.removeMap(groupId))}
					>
						{m.map_remove()}
					</button>{/if}
				{#if notStored}<p role="alert" class="mt-2 text-red-700">{m.cover_failed()}</p>{/if}
			</div>
		{/if}

		{#if map.recordings.length === 0}<p class="mt-4">{m.map_empty()}</p>
		{:else}
			<h2 class="mt-6 font-heading text-2xl font-bold">{m.map_all()}</h2>
			{#each byName(map.recordings) as [name, recordings] (name)}
				<h3 class="mt-3 font-bold">{name || m.map_no_name()}</h3>
				{@render list(recordings)}
			{/each}
		{/if}
	{/if}
</div>
