<script lang="ts">
	import { onMount } from 'svelte';
	import { page } from '$app/state';
	import { isAxiosError, takeBack } from '#lib/api.ts';
	import type { TakeBackStatus } from '#lib/api.ts';
	import * as m from '#lib/i18n/messages.js';

	let asked = $state<TakeBackStatus | null>(null);
	let problem = $state('');

	async function load(): Promise<void> {
		problem = '';
		try {
			asked = (await takeBack.get(page.params['uuid'] ?? '')).data;
		} catch (err) {
			problem =
				isAxiosError(err) && err.response?.status === 404 ? m.take_back_unknown() : m.join_failed();
		}
	}
	onMount(load);

	const WORDS = { '': m.take_back_waits, removed: m.take_back_removed, kept: m.take_back_kept };
</script>

<svelte:head><title>{m.take_back_title()}</title></svelte:head>

<div class="mx-auto max-w-md px-4 py-12 font-body">
	{#if problem}
		<p role="alert">{problem}</p>
	{:else if !asked}
		<p>{m.activity_loading()}</p>
	{:else}
		<p>{asked.kind === 'problem' ? m.problem_title() : m.take_back_title()}</p>
		<h1 class="mt-1 break-words font-heading text-3xl font-black">{asked.recording_name}</h1>
		<p class="mt-4 text-lg">{WORDS[asked.decision]()}</p>
		{#if asked.answer}
			<blockquote class="mt-4 whitespace-pre-line break-words border-l-4 border-gray-900 pl-4">
				{asked.answer}
			</blockquote>
		{/if}
	{/if}
</div>
