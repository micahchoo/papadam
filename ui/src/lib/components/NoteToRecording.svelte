<script lang="ts">
	import { goto } from '$app/navigation';
	import { resolve } from '$app/paths';
	import { annotations } from '#lib/api.ts';
	import type { Annotation } from '#lib/api.ts';
	import { plainWords } from '#lib/plain-words.ts';
	import * as m from '#lib/i18n/messages.js';

	const { note, onclose }: { note: Annotation; onclose: () => void } = $props();

	const who = $derived(note.created_by?.username ?? m.news_someone());
	// svelte-ignore state_referenced_locally
	let name = $state(plainWords(note.annotation_text).slice(0, 100) || m.spoken_name({ name: who }));
	let busy = $state(false);
	let failed = $state(false);

	async function make(e: SubmitEvent): Promise<void> {
		e.preventDefault();
		busy = true;
		failed = false;
		try {
			const { data } = await annotations.toRecording(
				note.uuid,
				name,
				plainWords(note.annotation_text)
			);

			await goto(resolve(`groups/${data.group}/media/${data.uuid}`));
		} catch {
			failed = true;
			busy = false;
		}
	}
</script>

<form class="mt-3 font-body" onsubmit={make}>
	<label class="block text-sm">
		{m.spoken_how({ name: who })}
		<input
			bind:value={name}
			required
			maxlength="500"
			class="mt-1 block w-full border border-gray-400 bg-white p-2 text-base"
		/>
	</label>
	{#if failed}<p role="alert" class="text-sm text-red-700">{m.join_failed()}</p>{/if}
	<button
		class="mt-1 border border-gray-900 px-4 py-2 text-sm disabled:opacity-50"
		disabled={busy || !name.trim()}
	>
		{busy ? m.upload_sending() : m.spoken_make()}
	</button>
	<button type="button" class="px-3 py-2 text-sm underline" onclick={onclose}>
		{m.members_cancel()}
	</button>
</form>
