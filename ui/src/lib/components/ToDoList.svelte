<script lang="ts">
	import { toDos } from '#lib/api.ts';
	import type { ToDo, ToDoKind } from '#lib/api.ts';
	import ToDoForm from '#lib/components/ToDoForm.svelte';
	import ToDoItem from '#lib/components/ToDoItem.svelte';
	import * as m from '#lib/i18n/messages.js';
	import { offerUndo } from '#lib/undo.ts';

	/** What is open in a collection, or what was promised in one recording */
	const {
		groupId,
		mayAdd,
		recording,
		now
	}: {
		groupId: number;
		mayAdd: boolean;
		recording?: string;
		/** The second that is heard at this moment */
		now?: () => number;
	} = $props();

	let items = $state<ToDo[]>([]);
	let status = $state<'loading' | 'ready' | 'failed'>('loading');
	let adding = $state<ToDoKind | null>(null);
	let at = $state<number | undefined>();
	let failed = $state(false);

	// Without $derived the list loads again, and typed words are lost, each time the
	// page gets a new object of the same recording
	const group = $derived(groupId);
	const about = $derived(recording);

	async function load(): Promise<void> {
		status = 'loading';
		try {
			items = (await toDos.list(group, about)).data;
			status = 'ready';
		} catch {
			status = 'failed';
		}
	}
	$effect(() => {
		void load();
	});

	const open = $derived(items.filter((t) => !t.done_at));
	const done = $derived(items.filter((t) => t.done_at));
	const change = (next: ToDo): void => {
		items = items.map((t) => (t.uuid === next.uuid ? next : t));
	};

	function begin(kind: ToDoKind): void {
		at = now?.();
		adding = kind;
	}

	async function remove(item: ToDo): Promise<void> {
		failed = false;
		try {
			await toDos.remove(item.uuid);
			items = items.filter((t) => t.uuid !== item.uuid);
			offerUndo(m.thing_deleted({ name: item.text || m.todo_problem() }), async () => {
				await toDos.restore(item.uuid);
				await load();
			});
		} catch {
			failed = true;
		}
	}
</script>

{#snippet row(item: ToDo)}
	<ToDoItem
		{item}
		{groupId}
		{mayAdd}
		onchange={change}
		onremove={(gone: ToDo) => void remove(gone)}
	/>
{/snippet}

<div class="font-body">
	{#if mayAdd}
		{#if adding}
			<ToDoForm
				{groupId}
				kind={adding}
				{recording}
				{at}
				onadd={(item: ToDo) => {
					items = [...items, item];
					adding = null;
				}}
				oncancel={() => (adding = null)}
			/>
		{:else}
			{#if !recording}<p class="mb-3">{m.todo_what()}</p>{/if}
			<div class="flex flex-wrap gap-3">
				{#if !recording}
					<button class="btn" onclick={() => begin('problem')}>+ {m.todo_add_problem()}</button>
				{/if}
				<button class="btn" onclick={() => begin('promise')}>+ {m.todo_add_promise()}</button>
			</div>
		{/if}
	{/if}
	{#if failed}<p role="alert" class="mt-3 text-red-700">{m.join_failed()}</p>{/if}
	{#if status === 'loading'}
		<p class="mt-4">{m.activity_loading()}</p>
	{:else if status === 'failed'}
		<p role="alert" class="mt-4 text-red-700">
			{m.join_failed()}
			<button class="underline" onclick={() => void load()}>{m.activity_again()}</button>
		</p>
	{:else}
		{#if open.length}
			<ul class="mt-4 space-y-4">
				{#each open as item (item.uuid)}{@render row(item)}{/each}
			</ul>
		{:else if !recording && !adding}<p class="mt-4 text-gray-600">{m.todo_none_open()}</p>{/if}
		{#if done.length}
			<details class="mt-6">
				<summary class="cursor-pointer py-3 text-lg">
					{m.todo_done_list({ count: String(done.length) })}
				</summary>
				<ul class="mt-2 space-y-4">
					{#each done as item (item.uuid)}{@render row(item)}{/each}
				</ul>
			</details>
		{/if}
	{/if}
</div>
