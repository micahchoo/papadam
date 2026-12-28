<script lang="ts">
	import { onMount } from 'svelte';
	import { me } from '$lib/api';
	import * as m from '$lib/i18n/messages';
	import { canRecord } from '$lib/recorder';
	import Recorder from './Recorder.svelte';

	let url = $state<string | null>(null);
	let busy = $state(false);
	let failed = $state(false);

	async function run(action: () => Promise<string>): Promise<void> {
		busy = true;
		failed = false;
		try {
			url = await action();
		} catch {
			failed = true;
		} finally {
			busy = false;
		}
	}
	onMount(() => void run(async () => (await me.hello()).data.url));

	const save = (file: File) => void run(async () => (await me.setHello(file)).data.url);
	const remove = () =>
		void run(async () => {
			await me.removeHello();
			return '';
		});
</script>

<section class="mt-10 border-t-2 border-gray-900 pt-5">
	<h2 class="mb-2 font-heading text-2xl font-bold">{m.hello_title()}</h2>
	<p class="mb-4 text-gray-700">{m.hello_note()}</p>
	{#if url}
		<audio controls src={url} aria-label={m.hello_title()} class="mb-3 w-full"></audio>
		<button type="button" disabled={busy} class="mb-3 py-2 text-red-700 underline" onclick={remove}>{m.hello_remove()}</button>
	{/if}
	{#if busy}<p role="status">{m.activity_loading()}</p>
	{:else if canRecord()}<Recorder soundOnly onrecorded={save} />
	{:else}
		<input type="file" accept="audio/*" aria-label={m.hello_title()} onchange={(e: Event) => {
			const file = (e.currentTarget as HTMLInputElement).files?.[0];
			if (file) save(file);
		}} />
	{/if}
	{#if failed}<p role="alert" class="mt-2 text-red-700">{m.hello_failed()}</p>{/if}
</section>
