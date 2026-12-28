<script lang="ts">
	import { noteChanges } from '#lib/api.ts';
	import type { Annotation } from '#lib/api.ts';
	import { plainWords } from '#lib/plain-words.ts';
	import * as m from '#lib/i18n/messages.js';

	const { note, onclose }: { note: Annotation; onclose: () => void } = $props();

	// svelte-ignore state_referenced_locally
	const before = plainWords(note.annotation_text);
	let text = $state(before);
	let status = $state<'writing' | 'sending' | 'sent' | 'failed'>('writing');

	async function send(e: SubmitEvent): Promise<void> {
		e.preventDefault();
		status = 'sending';
		try {
			await noteChanges.propose(note.uuid, text.trim());
			status = 'sent';
		} catch {
			status = 'failed';
		}
	}
</script>

{#if status === 'sent'}
	<p role="status" class="mt-3 font-body text-sm">
		{m.correct_sent({ name: note.created_by?.username ?? m.news_someone() })}
	</p>
{:else}
	<form class="mt-3 font-body" onsubmit={send}>
		<label class="block text-sm">
			{m.correct_how()}
			<textarea
				bind:value={text}
				rows="3"
				maxlength="10000"
				class="mt-1 block w-full border border-gray-400 bg-white p-2 text-base"></textarea>
		</label>
		{#if status === 'failed'}<p role="alert" class="text-sm text-red-700">{m.join_failed()}</p>{/if}
		<button
			class="mt-1 border border-gray-900 px-4 py-2 text-sm disabled:opacity-50"
			disabled={status === 'sending' || !text.trim() || text.trim() === before.trim()}
		>
			{m.correct_send()}
		</button>
		<button type="button" class="px-3 py-2 text-sm underline" onclick={onclose}>
			{m.members_cancel()}
		</button>
	</form>
{/if}
