<script lang="ts">
	import { resolve } from '$app/paths';
	import { noteChanges } from '#lib/api.ts';
	import type { NoteChange } from '#lib/api.ts';
	import { plainWords } from '#lib/plain-words.ts';
	import * as m from '#lib/i18n/messages.js';

	const { change, ondone }: { change: NoteChange; ondone: () => void } = $props();
	let busy = $state(false);
	let failed = $state(false);

	async function decide(accept: boolean): Promise<void> {
		busy = true;
		failed = false;
		try {
			await noteChanges.decide(change.uuid, accept);
			ondone();
		} catch {
			failed = true;
		} finally {
			busy = false;
		}
	}
</script>

<section class="mt-4 border-2 border-gray-900 p-4">
	<h2 class="font-heading text-xl font-bold">{m.correct_asked({ name: change.who })}</h2>

	<a class="underline" href={resolve(`groups/${change.group}/media/${change.recording}`)}>
		{change.recording_name}
	</a>

	<dl class="mt-3">
		<dt class="text-sm text-gray-600">{m.correct_now()}</dt>
		<dd class="whitespace-pre-line break-words">{plainWords(change.now)}</dd>
		<dt class="mt-2 text-sm text-gray-600">{m.correct_new()}</dt>
		<dd class="whitespace-pre-line break-words font-bold">{change.text}</dd>
	</dl>
	{#if failed}<p role="alert" class="mt-2 text-red-700">{m.join_failed()}</p>{/if}
	<div class="mt-3 flex flex-wrap gap-3">
		<button
			disabled={busy}
			class="bg-brand-primary px-5 py-3 text-white disabled:opacity-50"
			onclick={() => void decide(true)}
		>
			{m.correct_accept()}
		</button>
		<button
			disabled={busy}
			class="border border-gray-900 px-5 py-3 disabled:opacity-50"
			onclick={() => void decide(false)}
		>
			{m.correct_decline()}
		</button>
	</div>
</section>
