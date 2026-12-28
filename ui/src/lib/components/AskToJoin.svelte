<script lang="ts">
	import { onMount } from 'svelte';
	import { asks } from '#lib/api.ts';
	import type { AskState } from '#lib/api.ts';
	import * as m from '#lib/i18n/messages.js';

	const { groupId }: { groupId: number } = $props();

	let answer = $state<AskState | null>(null);
	let words = $state('');
	let busy = $state(false);
	let failed = $state(false);
	/** It does not exist, or it is closed */
	let nothing = $state(false);

	onMount(async () => {
		try {
			answer = (await asks.state(groupId)).data.state;
		} catch {
			nothing = true;
		}
	});

	async function ask(e: SubmitEvent): Promise<void> {
		e.preventDefault();
		busy = true;
		failed = false;
		try {
			answer = (await asks.ask(groupId, words.trim())).data.state;
		} catch {
			failed = true;
		} finally {
			busy = false;
		}
	}
</script>

{#if nothing}
	<p class="text-red-700">{m.collection_failed()}</p>
{:else if answer !== null}
	<div class="max-w-md font-body">
		<h1 class="font-heading text-3xl font-black">{m.ask_private()}</h1>
		{#if answer === 'waiting'}
			<p role="status" class="mt-4 text-lg">{m.ask_waiting()}</p>
		{:else if answer === 'no'}
			<p role="status" class="mt-4 text-lg">{m.ask_no()}</p>
		{:else}
			<form class="mt-4" onsubmit={(e: SubmitEvent) => void ask(e)}>
				<label class="block">
					{m.ask_words()}
					<textarea
						bind:value={words}
						maxlength="300"
						rows="2"
						class="mt-1 block w-full border border-gray-400 bg-white p-2"></textarea>
				</label>
				<button
					disabled={busy}
					class="mt-4 w-full bg-brand-primary px-6 py-4 text-lg text-white disabled:opacity-50"
				>
					{m.ask_button()}
				</button>
			</form>
			{#if failed}<p role="alert" class="mt-2 text-red-700">{m.join_failed()}</p>{/if}
		{/if}
	</div>
{/if}
