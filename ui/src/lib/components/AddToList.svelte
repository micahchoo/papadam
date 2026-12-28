<script lang="ts">
	import { resolve } from '$app/paths';
	import { playLists } from '#lib/api.ts';
	import type { ShortList } from '#lib/api.ts';
	import * as m from '#lib/i18n/messages.js';

	const { recordings }: { recordings: string[] } = $props();

	let mine = $state<ShortList[] | null>(null);
	let name = $state('');
	let busy = $state(false);
	let failed = $state(false);
	let done = $state<ShortList | null>(null);

	async function run(work: () => Promise<void>): Promise<void> {
		busy = true;
		failed = false;
		try {
			await work();
		} catch {
			failed = true;
		} finally {
			busy = false;
		}
	}
	const open = () => run(async () => void (mine ??= (await playLists.mine()).data));
	const add = (list: ShortList) =>
		run(async () => void (done = (await playLists.add(list.uuid, recordings)).data));
	const create = (e: SubmitEvent) => {
		e.preventDefault();
		return run(async () => {
			done = (await playLists.create(name.trim(), recordings)).data;
			mine = [...(mine ?? []), done];
			name = '';
		});
	};
</script>

<details class="font-body" ontoggle={() => void open()}>
	<summary>{m.lists_add()}</summary>
	{#if mine?.length}
		<ul class="mb-4 flex flex-wrap gap-2">
			{#each mine as list (list.uuid)}
				<li>
					<button class="btn" disabled={busy} onclick={() => void add(list)}>+ {list.name}</button>
				</li>
			{/each}
		</ul>
	{/if}
	<form class="flex flex-wrap items-end gap-3" onsubmit={(e: SubmitEvent) => void create(e)}>
		<label class="min-w-0 flex-1 basis-48">
			{m.lists_new()}
			<input bind:value={name} required maxlength="120" class="field mt-1 block w-full" />
		</label>
		<button class="btn" disabled={busy || !name.trim()}>{m.lists_add()}</button>
	</form>
	{#if done}
		<p role="status" class="mt-3">
			✓ <a class="underline" href={resolve(`lists/${done.uuid}`)}>
				{m.lists_added({ name: done.name })}
			</a>
		</p>
	{/if}
	{#if failed}<p role="alert" class="mt-3 text-red-700">{m.join_failed()}</p>{/if}
</details>
