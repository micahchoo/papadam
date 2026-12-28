<script lang="ts">
	import { resolve } from '$app/paths';
	import { receipts, takeBack } from '#lib/api.ts';
	import type { RequestKind } from '#lib/api.ts';
	import * as m from '#lib/i18n/messages.js';

	const {
		uuid,
		kind,
		paper = ''
	}: {
		uuid: string;
		kind: RequestKind;
		/** The key on the paper of the speaker, who may not open the recording otherwise */
		paper?: string;
	} = $props();
	const isProblem = $derived(kind === 'problem');

	// svelte-ignore state_referenced_locally
	const key = `papadam:asked:${kind}:${uuid}`;
	// The speaker may have no account, so this device remembers the link
	let asked = $state(localStorage.getItem(key));
	let who = $state('');
	let reason = $state('');
	let busy = $state(false);
	let failed = $state(false);

	const link = $derived(`${window.location.origin}${resolve('')}take-back/${asked ?? ''}`);

	async function ask(e: SubmitEvent): Promise<void> {
		e.preventDefault();
		busy = true;
		failed = false;
		try {
			const sent = paper
				? receipts.ask(paper, kind, who, reason)
				: takeBack.ask(uuid, kind, who, reason);
			asked = (await sent).data.uuid;
			localStorage.setItem(key, asked);
		} catch {
			failed = true;
		} finally {
			busy = false;
		}
	}
</script>

{#if asked}
	<div role="status" class="mt-6 border-l-4 border-gray-900 pl-4 font-body">
		<p>{m.take_back_sent()}</p>
		<a href={link} class="mt-1 block break-all underline">{link}</a>
	</div>
{:else}
	<details class="mt-6 font-body">
		<summary class="cursor-pointer py-2">
			{isProblem ? m.problem_question() : m.take_back_question()}
		</summary>
		<form class="mt-2 space-y-3" onsubmit={(e: SubmitEvent) => void ask(e)}>
			<p>{isProblem ? m.problem_how() : m.take_back_how()}</p>
			<label class="block">
				{isProblem ? m.problem_who() : m.take_back_who()}
				<input
					bind:value={who}
					required={!isProblem}
					maxlength="200"
					class="mt-1 block w-full border border-gray-400 bg-white p-2"
				/>
			</label>
			<label class="block">
				{isProblem ? m.problem_what() : m.take_back_reason()}
				<textarea
					bind:value={reason}
					required={isProblem}
					maxlength="2000"
					rows="2"
					class="mt-1 block w-full border border-gray-400 bg-white p-2"></textarea>
			</label>
			{#if failed}<p role="alert" class="text-red-700">{m.join_failed()}</p>{/if}
			<button disabled={busy || !(isProblem ? reason : who).trim()} class="btn">
				{m.take_back_ask()}
			</button>
		</form>
	</details>
{/if}
