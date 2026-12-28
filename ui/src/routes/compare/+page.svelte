<script lang="ts">
	import { goto } from '$app/navigation';
	import { resolve } from '$app/paths';
	import { page } from '$app/state';
	import { archive } from '#lib/api.ts';
	import type { MediaStore } from '#lib/api.ts';
	import Compare from '#lib/components/Compare.svelte';
	import RecordingPicker from '#lib/components/RecordingPicker.svelte';
	import * as m from '#lib/i18n/messages.js';

	// The address holds both, so that the comparison can be shared
	const a = $derived(page.url.searchParams.get('a') ?? '');

	const b = $derived(page.url.searchParams.get('b') ?? '');
	const load = async (uuid: string): Promise<MediaStore | null> =>
		uuid ? (await archive.get(uuid)).data : null;
	const both = $derived(Promise.all([load(a), load(b)]));

	const plays = (r: MediaStore): boolean => /^(audio|video)\//.test(r.file_extension);

	function choose(uuid: string): void {
		const next = new URLSearchParams(a ? { a, b: uuid } : { a: uuid });
		void goto(resolve(`compare?${next.toString()}`));
	}
</script>

<svelte:head><title>{m.compare_title()}</title></svelte:head>

<div class="mx-auto max-w-4xl px-4 py-6 font-body">
	<h1 class="mb-5 font-heading text-3xl font-bold">{m.compare_title()}</h1>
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
			<RecordingPicker
				label={m.compare_choose()}
				like={a}
				fits={plays}
				onchoose={(r: MediaStore) => choose(r.uuid)}
			/>
		{/if}
	{:catch}
		<p role="alert" class="text-red-700">{m.compare_failed()}</p>
	{/await}
</div>
