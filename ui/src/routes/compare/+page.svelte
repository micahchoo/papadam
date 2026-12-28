<script lang="ts">
	import { goto } from '$app/navigation';
	import { resolve } from '$app/paths';
	import { page } from '$app/state';
	import { archive } from '#lib/api.ts';
	import type { MediaStore } from '#lib/api.ts';
	import Compare from '#lib/components/Compare.svelte';
	import RecordingRow from '#lib/components/RecordingRow.svelte';
	import * as m from '#lib/i18n/messages.js';

	// The address holds both, so that the comparison can be shared
	const a = $derived(page.url.searchParams.get('a') ?? '');

	const b = $derived(page.url.searchParams.get('b') ?? '');
	const load = async (uuid: string): Promise<MediaStore | null> =>
		uuid ? (await archive.get(uuid)).data : null;
	const both = $derived(Promise.all([load(a), load(b)]));

	let word = $state('');
	let choices = $state<MediaStore[]>([]);
	let searched = $state(false);
	let failed = $state(false);
	const plays = (list: MediaStore[]): MediaStore[] =>
		list.filter((r) => r.uuid !== a && /^(audio|video)\//.test(r.file_extension));

	$effect(() => {
		if (!a || b) return;
		searched = false;
		archive.similar(a).then(
			({ data }) => (choices = plays(data)),
			() => undefined
		);
	});

	async function find(e: SubmitEvent): Promise<void> {
		e.preventDefault();
		if (!word.trim()) return;
		failed = false;
		try {
			choices = plays((await archive.list({ search: word.trim() })).data.results);
			searched = true;
		} catch {
			failed = true;
		}
	}

	function choose(uuid: string): void {
		const next = new URLSearchParams(a ? { a, b: uuid } : { a: uuid });
		void goto(resolve(`compare?${next.toString()}`));
	}
</script>

<svelte:head><title>{m.compare_title()}</title></svelte:head>

<div class="mx-auto max-w-4xl px-4 py-6 font-body">
	<h1 class="mb-5 font-heading text-3xl font-black">{m.compare_title()}</h1>
	{#await both}
		<p>{m.activity_loading()}</p>
	{:then [first, second]}
		{#if first && second}
			{#key first.uuid + second.uuid}
				<Compare {first} {second} />
			{/key}

			<p class="mt-8">
				<a class="underline" href={resolve(`compare?a=${first.uuid}`)}>{m.compare_other()}</a>
			</p>
		{:else}
			{#if first}<p class="mb-4 text-lg">
					<span class="text-gray-600">{m.compare_first()}:</span> <strong>{first.name}</strong>
				</p>{/if}
			<form role="search" onsubmit={(e: SubmitEvent) => void find(e)}>
				<label for="other" class="text-lg">{m.compare_choose()}</label>
				<div class="mt-1 flex">
					<input
						id="other"
						type="search"
						bind:value={word}
						class="min-w-0 flex-1 border border-gray-500 bg-white px-3 py-2.5"
					/>
					<button class="bg-brand-primary px-5 py-2.5 text-white">{m.search_go()}</button>
				</div>
			</form>
			{#if failed}<p role="alert" class="mt-3 text-red-700">{m.search_failed()}</p>{/if}
			{#if searched && choices.length === 0}<p role="status" class="mt-3">{m.search_none()}</p>{/if}
			{#if !searched && choices.length}<h2 class="mt-6 font-heading text-xl font-bold">
					{m.similar_title()}
				</h2>{/if}
			<ul class="divide-y divide-gray-300">
				{#each choices as r (r.uuid)}<RecordingRow
						recording={r}
						onchoose={() => choose(r.uuid)}
					/>{/each}
			</ul>
		{/if}
	{:catch}
		<p role="alert" class="text-red-700">{m.compare_failed()}</p>
	{/await}
</div>
