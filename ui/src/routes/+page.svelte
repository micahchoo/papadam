<script lang="ts">
	import { onMount } from 'svelte';
	import { resolve } from '$app/paths';
	import { archive, groups } from '#lib/api.ts';
	import type { GroupInList, MediaStore } from '#lib/api.ts';
	import GuideInvitation from '#lib/components/GuideInvitation.svelte';
	import InstallInvitation from '#lib/components/InstallInvitation.svelte';
	import Mark from '#lib/components/Mark.svelte';
	import RecordingRow from '#lib/components/RecordingRow.svelte';
	import * as m from '#lib/i18n/messages.js';
	import { waitingToEnd } from '#lib/resume.ts';
	import { isAuthenticated, uiConfig } from '#lib/stores.ts';

	const NEWEST = 6;
	let goOn = $state<MediaStore[]>([]);
	let newest = $state<MediaStore[] | null>(null);
	let collections = $state<GroupInList[]>([]);
	let failed = $state(false);

	async function load(): Promise<void> {
		failed = false;
		const known = $isAuthenticated;
		// What was not finished is a gift, not a need: without it the page still works
		void Promise.allSettled(waitingToEnd(3).map((uuid) => archive.get(uuid))).then((all) => {
			goOn = all.flatMap((r) => (r.status === 'fulfilled' ? [r.value.data] : []));
		});
		try {
			const [recordings, places] = await Promise.all([
				archive.list({
					searchFrom: known ? 'my_collections' : 'public',
					order: 'newest',
					page_size: NEWEST
				}),
				groups.list({ membership: known ? 'joined' : 'available' })
			]);
			newest = recordings.data.results;
			collections = places.data.results.slice(0, 6);
		} catch {
			failed = true;
		}
	}
	onMount(() => void load());
	const address = (r: MediaStore): string => resolve(`groups/${r.group.id}/media/${r.uuid}`);
</script>

<svelte:head><title>{$uiConfig?.brand_name || 'Papad.alt'}</title></svelte:head>

<div class="mx-auto max-w-3xl px-4 py-6 font-body">
	{#if !$isAuthenticated}
		<section class="mb-8 rounded-card bg-brand-primary p-6 text-white">
			<h1 class="text-3xl font-bold text-white">{$uiConfig?.brand_name || 'Papad.alt'}</h1>
			<p class="mt-2 text-lg">{m.home_about()}</p>
		</section>
	{:else}
		<h1 class="sr-only">{m.nav_home()}</h1>
	{/if}
	<GuideInvitation />

	{#if goOn.length}
		<section class="mb-8">
			<h2>{m.home_go_on()}</h2>
			<ul>
				{#each goOn as r (r.uuid)}<RecordingRow recording={r} href={address(r)} />{/each}
			</ul>
		</section>
	{/if}

	<section class="mb-8">
		<h2>{m.home_new()}</h2>
		{#if failed}
			<p role="alert" class="mt-2 text-red-700">
				{m.home_failed()}
				<button class="underline" onclick={() => void load()}>{m.activity_again()}</button>
			</p>
		{:else if newest === null}
			<p class="mt-2 text-gray-600">{m.activity_loading()}</p>
		{:else if newest.length === 0}
			<p class="mt-2">{m.home_none()}</p>
		{:else}
			<ul>
				{#each newest as r (r.uuid)}<RecordingRow recording={r} href={address(r)} />{/each}
			</ul>
		{/if}
	</section>

	{#if collections.length}
		<section class="mb-8">
			<div class="flex items-baseline justify-between gap-4">
				<h2>{m.nav_collections()}</h2>
				<a href={resolve('groups')} class="py-2 underline">{m.see_all()}</a>
			</div>
			<ul class="mt-3 grid grid-cols-2 gap-4 sm:grid-cols-3">
				{#each collections as g (g.id)}
					<li>
						<a href={resolve(`groups/${g.id}`)} class="block hover:underline">
							<Mark group={g} class="aspect-[3/2] w-full overflow-hidden rounded-card" />
							<span class="mt-2 block break-words font-semibold">{g.name}</span>
						</a>
					</li>
				{/each}
			</ul>
		</section>
	{/if}
	{#if $isAuthenticated}<InstallInvitation />{/if}
</div>
