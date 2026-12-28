<script lang="ts">
	import { onMount } from 'svelte';
	import { page } from '$app/state';
	import { numbers } from '#lib/api.ts';
	import NumbersCard from '#lib/components/NumbersCard.svelte';
	import * as m from '#lib/i18n/messages.js';
	import type { ArchiveNumbers } from '#lib/numbers.ts';

	let seen = $state<ArchiveNumbers | null>(null);
	let failed = $state(false);

	onMount(async () => {
		try {
			seen = (await numbers.of(page.params['token'] ?? '')).data;
		} catch {
			failed = true;
		}
	});
</script>

<svelte:head>
	<title>{m.nums_share_text({ name: seen?.name ?? '…' })}</title>
	<meta name="robots" content="noindex" />
</svelte:head>

<div class="mx-auto max-w-xl px-4 py-8 font-body">
	{#if seen}
		<h1 class="mb-4 break-words text-3xl font-bold">{seen.name}</h1>
		<div class="card p-5"><NumbersCard numbers={seen} /></div>
		<p class="mt-4 text-gray-700">{m.nums_page_note()}</p>
	{:else if failed}
		<p role="alert">{m.nums_silent()}</p>
	{:else}
		<p role="status">{m.activity_loading()}</p>
	{/if}
</div>
