<script lang="ts">
	import { resolve } from '$app/paths';
	import { takeBack } from '#lib/api.ts';
	import type { TakeBackRequest } from '#lib/api.ts';
	import * as m from '#lib/i18n/messages.js';

	const { request, ondone }: { request: TakeBackRequest; ondone: () => void } = $props();

	let answer = $state('');
	let busy = $state(false);
	let error = $state('');

	async function decide(decision: 'removed' | 'kept'): Promise<void> {
		if (decision === 'kept' && !answer.trim()) {
			error = m.take_back_say_why();
			return;
		}
		busy = true;
		error = '';
		try {
			await takeBack.answer(request.uuid, decision, answer);
			ondone();
		} catch {
			error = m.join_failed();
		} finally {
			busy = false;
		}
	}
</script>

<section class="mt-4 border-2 border-gray-900 p-4">
	<h2 class="font-heading text-xl font-bold">
		{request.kind === 'problem'
			? m.problem_reported({ name: request.recording_name })
			: m.take_back_asked({ name: request.recording_name })}
	</h2>
	<p class="mt-2 break-words"><strong>{request.who || m.news_someone()}</strong></p>
	{#if request.reason}<p class="mt-1 whitespace-pre-line break-words">{request.reason}</p>{/if}
	{#if request.recording}
		<a
			class="mt-2 inline-block underline"
			href={resolve(`groups/${request.group}/media/${request.recording}`)}
		>
			{m.take_back_listen()}
		</a>
	{/if}
	<label class="mt-3 block">
		{request.kind === 'problem' ? m.problem_your_answer() : m.take_back_your_answer()}
		<textarea
			bind:value={answer}
			maxlength="2000"
			rows="2"
			class="mt-1 block w-full border border-gray-400 bg-white p-2"></textarea>
	</label>
	{#if error}<p role="alert" class="mt-2 text-red-700">{error}</p>{/if}
	<div class="mt-3 flex flex-wrap gap-3">
		<button
			disabled={busy}
			class="bg-brand-primary px-5 py-3 text-white disabled:opacity-50"
			onclick={() => void decide('removed')}
		>
			{m.take_back_remove()}
		</button>
		<button
			disabled={busy}
			class="border border-gray-900 px-5 py-3 disabled:opacity-50"
			onclick={() => void decide('kept')}
		>
			{m.take_back_keep()}
		</button>
	</div>
	<p class="mt-2 text-sm text-gray-600">{m.take_back_bin_note()}</p>
</section>
