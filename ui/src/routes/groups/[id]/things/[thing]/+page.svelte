<script lang="ts">
	import { goto } from '$app/navigation';
	import { resolve } from '$app/paths';
	import { page } from '$app/state';
	import { isAxiosError, things } from '#lib/api.ts';
	import type { MediaStore, Thing } from '#lib/api.ts';
	import Cook from '#lib/components/Cook.svelte';
	import Picture from '#lib/components/Picture.svelte';
	import RecipeSteps from '#lib/components/RecipeSteps.svelte';
	import RecordingPicker from '#lib/components/RecordingPicker.svelte';
	import RecordingRow from '#lib/components/RecordingRow.svelte';
	import ThingForm from '#lib/components/ThingForm.svelte';
	import * as m from '#lib/i18n/messages.js';
	import { THING_KINDS } from '#lib/thing-kinds.ts';
	import { offerUndo } from '#lib/undo.ts';

	const uuid = $derived(page.params['thing'] ?? '');
	const groupId = $derived(Number(page.params['id'] ?? 0));
	const back = $derived(resolve(`groups/${groupId}?part=things`));

	let thing = $state.raw<Thing | null>(null);
	let problem = $state('');
	let failed = $state(false);
	let editing = $state(false);
	let cooking = $state(false);

	$effect(() => {
		thing = null;
		problem = '';
		things.get(uuid).then(
			({ data }) => (thing = data),
			(err: unknown) =>
				(problem =
					isAxiosError(err) && err.response?.status === 404 ? m.thing_gone() : m.join_failed())
		);
	});

	async function link(uuids: string[]): Promise<void> {
		failed = false;
		try {
			thing = (await things.setRecordings(uuid, uuids)).data;
		} catch {
			failed = true;
		}
	}
	const linked = $derived(thing?.recordings.map((r) => r.uuid) ?? []);

	async function remove(): Promise<void> {
		if (!thing) return;
		const { name } = thing;
		const here = page.url.pathname;
		failed = false;
		try {
			await things.remove(uuid);
			await goto(back);
			offerUndo(m.thing_deleted({ name }), async () => {
				await things.restore(uuid);
				await goto(here);
			});
		} catch {
			failed = true;
		}
	}
</script>

<svelte:head><title>{thing?.name ?? m.part_things()}</title></svelte:head>

<div class="mx-auto max-w-3xl px-4 py-6 font-body">
	<a href={back} class="underline">&larr; {thing?.group_name ?? m.part_things()}</a>
	{#if problem}
		<p role="alert" class="mt-4">{problem}</p>
	{:else if !thing}
		<p class="mt-4">{m.activity_loading()}</p>
	{:else if editing}
		<ThingForm
			{groupId}
			{thing}
			onsaved={(next: Thing) => {
				thing = next;
				editing = false;
			}}
			oncancel={() => (editing = false)}
		/>
	{:else}
		<p class="mt-4 text-gray-600">{THING_KINDS[thing.kind].one()}</p>
		<h1 class="break-words">{thing.name}</h1>
		{#if thing.picture}
			<Picture src={thing.picture} alt={thing.name} class="mt-4 max-h-96 rounded-card" />
		{/if}
		{#if thing.voice}
			<audio
				controls
				preload="none"
				src={thing.voice}
				aria-label={m.thing_hear({ name: thing.name })}
				class="mt-4 w-full"
			></audio>
		{/if}
		{#if thing.text}
			{#if thing.kind === 'recipe'}
				<h2 class="mt-6">{m.thing_needs_title()}</h2>
				<ul class="ml-5 mt-2 list-disc text-lg">
					{#each thing.text.split('\n').filter((l) => l.trim()) as line, i (i)}
						<li class="break-words">{line}</li>
					{/each}
				</ul>
			{:else}
				<p class="mt-4 whitespace-pre-line break-words text-lg">{thing.text}</p>
			{/if}
		{/if}

		{#if thing.steps.length}
			<button class="btn btn-main mt-6" onclick={() => (cooking = true)}>
				▶ {m.cook_start()}
			</button>
			<ol class="mt-4 space-y-4">
				{#each thing.steps as step, i (step.id)}
					<li class="card p-4">
						<p class="whitespace-pre-line break-words text-lg">
							<span class="font-bold">{i + 1}.</span>
							{step.text}
						</p>
						{#if step.picture}
							<Picture src={step.picture} alt="" class="mt-2 max-h-64 rounded-xl" />
						{/if}
						{#if step.voice}
							<audio
								controls
								preload="none"
								src={step.voice}
								aria-label={m.step_number({
									number: String(i + 1),
									count: String(thing.steps.length)
								})}
								class="mt-2 w-full"
							></audio>
						{/if}
					</li>
				{/each}
			</ol>
		{/if}

		{#if thing.recordings.length}
			<h2 class="mt-8">{m.thing_recordings()}</h2>
			<ul>
				{#each thing.recordings as r (r.uuid)}
					<RecordingRow recording={r} href={resolve(`groups/${r.group.id}/media/${r.uuid}`)}>
						{#if thing.may_change}
							<button
								class="ml-20 py-1 text-gray-600 underline"
								aria-label={m.thing_unlink({ name: r.name })}
								onclick={() => void link(linked.filter((u) => u !== r.uuid))}
							>
								{m.draft_remove()}
							</button>
						{/if}
					</RecordingRow>
				{/each}
			</ul>
		{/if}

		{#if failed}<p role="alert" class="mt-4 text-red-700">{m.join_failed()}</p>{/if}
		{#if thing.may_change}
			<div class="tools mt-8">
				<details>
					<summary>{m.thing_link()}</summary>
					<RecordingPicker
						label={m.search_label()}
						fits={(r: MediaStore) => !linked.includes(r.uuid)}
						onchoose={(r: MediaStore) => void link([...linked, r.uuid])}
					/>
				</details>
				{#if thing.kind === 'recipe'}
					<RecipeSteps {thing} onchange={(next: Thing) => (thing = next)} />
				{/if}
			</div>
			<div class="mt-4 flex flex-wrap gap-3">
				<button class="btn" onclick={() => (editing = true)}>{m.media_menu_edit()}</button>
				<button class="btn btn-warn" onclick={() => void remove()}>{m.delete_confirm()}</button>
			</div>
		{/if}
	{/if}
</div>
{#if cooking && thing}<Cook {thing} onend={() => (cooking = false)} />{/if}
