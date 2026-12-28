<script lang="ts">
	import { toDos } from '#lib/api.ts';
	import type { ToDo, ToDoKind } from '#lib/api.ts';
	import { clock } from '#lib/clock.ts';
	import DraftFile from '#lib/components/DraftFile.svelte';
	import * as m from '#lib/i18n/messages.js';

	const {
		groupId,
		kind,
		recording,
		at,
		onadd,
		oncancel
	}: {
		groupId: number;
		kind: ToDoKind;
		/** Where it was said */
		recording?: string | undefined;
		at?: number | undefined;
		onadd: (item: ToDo) => void;
		oncancel: () => void;
	} = $props();

	let text = $state('');
	let who = $state('');
	let due = $state('');
	let place = $state('');
	let picture = $state<File | '' | undefined>();
	let voice = $state<File | '' | undefined>();
	let busy = $state(false);
	let failed = $state(false);

	async function add(e: SubmitEvent): Promise<void> {
		e.preventDefault();
		busy = true;
		failed = false;
		try {
			const { data } = await toDos.create(groupId, {
				kind,
				text: text.trim(),
				who: who.trim(),
				due,
				place: place.trim(),
				picture: picture ?? undefined,
				voice: voice ?? undefined,
				recording,
				at
			});
			onadd(data);
		} catch {
			failed = true;
		} finally {
			busy = false;
		}
	}
</script>

<form class="card my-4 p-5 font-body" onsubmit={(e: SubmitEvent) => void add(e)}>
	<h2 class="mb-3">{kind === 'promise' ? m.todo_add_promise() : m.todo_add_problem()}</h2>
	{#if at !== undefined}<p class="mb-3">{m.todo_at({ time: clock(at) })}</p>{/if}
	<label class="mb-4 block">
		{kind === 'promise' ? m.todo_promise_text() : m.todo_problem_text()}
		<textarea bind:value={text} rows="2" maxlength="500" class="field mt-1 block w-full"></textarea>
	</label>
	{#if kind === 'problem'}
		<DraftFile kind="voice" label={m.todo_say()} bind:value={voice} />
		<DraftFile kind="photo" label={m.photo_add()} bind:value={picture} />
		<label class="mb-4 block">
			{m.place_name()}
			<input bind:value={place} maxlength="120" class="field mt-1 block w-full" />
		</label>
	{/if}
	<label class="mb-4 block">
		{m.todo_who()}
		<input bind:value={who} maxlength="200" class="field mt-1 block w-full" />
	</label>
	<label class="mb-4 block">
		{m.todo_due()}
		<input type="date" bind:value={due} class="field mt-1 block" />
	</label>
	{#if failed}<p role="alert" class="mb-3 text-red-700">{m.set_not_saved()}</p>{/if}
	<div class="flex flex-wrap gap-3">
		<button class="btn btn-main" disabled={busy || !(text.trim() || picture || voice)}>
			{busy ? m.edit_saving() : m.edit_save()}
		</button>
		<button type="button" class="btn" onclick={oncancel}>{m.members_cancel()}</button>
	</div>
</form>
