<script lang="ts">
	import { resolve } from '$app/paths';
	import { toDos } from '#lib/api.ts';
	import type { ToDo } from '#lib/api.ts';
	import DraftFile from '#lib/components/DraftFile.svelte';
	import Picture from '#lib/components/Picture.svelte';
	import * as m from '#lib/i18n/messages.js';
	import { dateLocale } from '#lib/stores.ts';

	const {
		item,
		groupId,
		mayAdd,
		onchange,
		onremove
	}: {
		item: ToDo;
		groupId: number;
		mayAdd: boolean;
		onchange: (item: ToDo) => void;
		onremove: (item: ToDo) => void;
	} = $props();

	let proving = $state(false);
	let text = $state('');
	let photo = $state<File | '' | undefined>();
	let busy = $state(false);
	let failed = $state(false);

	const day = (iso: string): string =>
		// A day without a time belongs to this place, not to London
		new Date(iso.length === 10 ? `${iso}T00:00` : iso).toLocaleDateString($dateLocale, {
			dateStyle: 'medium'
		});
	const now = new Date();
	const today = new Date(now.getTime() - now.getTimezoneOffset() * 60_000)
		.toISOString()
		.slice(0, 10);
	const late = $derived(!item.done_at && item.due !== null && item.due < today);

	async function run(work: () => Promise<{ data: ToDo }>): Promise<void> {
		busy = true;
		failed = false;
		try {
			onchange((await work()).data);
			proving = false;
		} catch {
			failed = true;
		} finally {
			busy = false;
		}
	}
	const facts = $derived(
		[item.kind === 'promise' ? m.todo_promise() : m.todo_problem(), item.who, item.place].filter(
			Boolean
		)
	);
</script>

<li class={['card p-5 font-body', late && 'border-l-4 border-l-red-700']}>
	<p class="text-gray-600">{facts.join(' · ')}</p>
	{#if item.text}
		<p class="mt-1 whitespace-pre-line break-words text-lg font-semibold">{item.text}</p>
	{/if}
	{#if item.voice}
		<audio controls preload="none" src={item.voice} aria-label={m.todo_say()} class="mt-2 w-full"
		></audio>
	{/if}
	{#if item.picture}<Picture
			src={item.picture}
			alt={item.text}
			class="mt-2 max-h-64 rounded-xl"
		/>{/if}
	<p class={['mt-2', late && 'font-semibold text-red-700']}>
		{#if item.done_at}
			✓ {m.todo_done_on({ day: day(item.done_at), name: item.done_by || m.did_guest() })}
		{:else if late && item.due}{m.todo_late({ day: day(item.due) })}
		{:else if item.due}{m.todo_until({ day: day(item.due) })}
		{:else}{m.todo_since({ day: day(item.created_at) })}{/if}
	</p>
	{#if item.done_text}<p class="mt-1 break-words">{item.done_text}</p>{/if}
	{#if item.done_picture}
		<Picture src={item.done_picture} alt={m.todo_done_photo()} class="mt-2 max-h-64 rounded-xl" />
	{/if}
	{#if item.recording}
		<a
			class="mt-2 inline-block py-1 underline"
			href={resolve(
				`groups/${groupId}/media/${item.recording}${item.at === null ? '' : `?t=${Math.floor(item.at)}`}`
			)}
		>
			{m.todo_said_in({ name: item.recording_name })}
		</a>
	{/if}

	{#if proving}
		<form
			class="mt-4 border-t border-line pt-4"
			onsubmit={(e: SubmitEvent) => {
				e.preventDefault();
				void run(() =>
					toDos.done(item.uuid, { text: text.trim(), done_picture: photo ?? undefined })
				);
			}}
		>
			<label class="mb-4 block">
				{m.todo_done_how()}
				<input bind:value={text} maxlength="500" class="field mt-1 block w-full" />
			</label>
			<DraftFile kind="photo" label={m.todo_done_photo()} bind:value={photo} />
			<div class="flex flex-wrap gap-3">
				<button class="btn btn-main" disabled={busy}>✓ {m.todo_done()}</button>
				<button type="button" class="btn" onclick={() => (proving = false)}>
					{m.members_cancel()}
				</button>
			</div>
		</form>
	{:else if mayAdd}
		<div class="mt-3 flex flex-wrap gap-3">
			{#if item.done_at}
				<button
					class="py-2 underline"
					disabled={busy}
					onclick={() => void run(() => toDos.notDone(item.uuid))}
				>
					{m.todo_not_done()}
				</button>
			{:else}
				<button class="btn" onclick={() => (proving = true)}>✓ {m.todo_done()}</button>
			{/if}
			{#if item.may_change}
				<button class="px-3 py-2 text-red-700 underline" onclick={() => onremove(item)}>
					{m.delete_confirm()}
				</button>
			{/if}
		</div>
	{/if}
	{#if failed}<p role="alert" class="mt-2 text-red-700">{m.set_not_saved()}</p>{/if}
</li>
