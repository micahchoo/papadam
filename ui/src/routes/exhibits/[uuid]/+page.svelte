<script lang="ts">
	import { onMount } from 'svelte';
	import { goto } from '$app/navigation';
	import { resolve } from '$app/paths';
	import { page } from '$app/state';
	import { exhibits } from '#lib/api.ts';
	import type { Exhibit } from '#lib/api.ts';
	import ExhibitWalk from '#lib/components/ExhibitWalk.svelte';
	import ItemView from '#lib/components/ItemView.svelte';
	import ShareLink from '#lib/components/ShareLink.svelte';
	import { stepsOf } from '#lib/exhibit-steps.ts';
	import type { Step } from '#lib/exhibit-steps.ts';
	import * as m from '#lib/i18n/messages.js';
	import { canChange, exhibitEnabled } from '#lib/stores.ts';

	const uuid = $derived(page.params['uuid'] ?? '');

	let exhibit = $state<Exhibit | null>(null);
	let steps = $state<Step[]>([]);
	let failed = $state(false);
	let walking = $state(false);

	onMount(async () => {
		if (!$exhibitEnabled) {
			await goto(resolve(''));
			return;
		}
		try {
			const { data } = await exhibits.get(uuid);
			steps = await stepsOf(data.blocks);
			exhibit = data;
		} catch {
			failed = true;
		}
	});
</script>

<svelte:head>
	{#if exhibit}<title>{exhibit.title}</title>{/if}
</svelte:head>

<div class="mx-auto max-w-3xl px-4 py-8 font-body">
	{#if failed}
		<p role="alert" class="text-red-700">{m.exhibit_gone()}</p>
	{:else if !exhibit}
		<p class="text-gray-600">{m.activity_loading()}</p>
	{:else}
		<h1 class="break-words font-heading text-4xl font-black tracking-tight">{exhibit.title}</h1>

		{#if exhibit.description}
			<p class="mt-3 whitespace-pre-line text-gray-700">{exhibit.description}</p>
		{/if}

		{#if !exhibit.is_public}
			<p class="mt-3 inline-block bg-gray-900 px-2 py-1 text-sm text-white">
				{m.exhibit_private()}
			</p>
		{/if}

		{#if steps.length > 0}
			<button
				class="mt-6 w-full bg-brand-primary px-6 py-5 text-xl text-white sm:w-auto"
				onclick={() => (walking = true)}
			>
				▶ {m.walk_start()}
			</button>
		{/if}
		<div class="mt-4 flex flex-wrap items-center gap-x-5 gap-y-2">
			{#if exhibit.is_public}<ShareLink kind="exhibit" uuid={exhibit.uuid} name={exhibit.title} />
			{/if}

			<a href={resolve(`exhibits/${exhibit.uuid}/booklet`)} class="py-2 underline">
				{m.booklet_title()}
			</a>

			{#if $canChange(exhibit.group, exhibit.created_by)}
				<a href={resolve(`exhibits/${exhibit.uuid}/edit`)} class="py-2 underline">
					{m.exhibits_edit()}
				</a>
			{/if}
		</div>

		{#if steps.length === 0}
			<p class="mt-8 text-gray-600">{m.exhibit_no_blocks()}</p>
		{:else}
			<ol class="mt-8 space-y-8">
				{#each steps as step (step.block.id)}
					<li class="border-t border-gray-300 pt-5">
						<ItemView {step} />
						{#if step.recording}
							<a
								href={resolve(`groups/${step.recording.group.id}/media/${step.recording.uuid}`)}
								class="mt-2 inline-block py-2 text-sm underline"
							>
								{m.exhibit_open_recording()}
							</a>
						{/if}
					</li>
				{/each}
			</ol>
		{/if}
		<p class="mt-8">
			<a href={resolve('exhibits')} class="text-sm underline">{m.exhibit_all_link()}</a>
		</p>
	{/if}
</div>

{#if walking && exhibit}
	<ExhibitWalk {exhibit} {steps} onclose={() => (walking = false)} />
{/if}
