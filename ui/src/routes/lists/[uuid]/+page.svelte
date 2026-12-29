<script lang="ts">
	import { onMount } from 'svelte';
	import { goto } from '$app/navigation';
	import { resolve } from '$app/paths';
	import { page } from '$app/state';
	import { isAxiosError, playLists } from '#lib/api.ts';
	import type { MediaStore, PlayList } from '#lib/api.ts';
	import LinkToShare from '#lib/components/LinkToShare.svelte';
	import RadioProgramme from '#lib/components/RadioProgramme.svelte';
	import RecordingRow from '#lib/components/RecordingRow.svelte';
	import * as m from '#lib/i18n/messages.js';
	import { playInRow } from '#lib/queue.ts';
	import { offerUndo } from '#lib/undo.ts';

	const uuid = $derived(page.params['uuid'] ?? '');
	let list = $state.raw<PlayList | null>(null);
	let problem = $state('');
	let failed = $state(false);
	let busy = $state(false);
	let name = $state('');

	const show = (next: PlayList): void => {
		list = next;
		name = next.name;
	};

	onMount(async () => {
		try {
			show((await playLists.get(uuid)).data);
		} catch (err) {
			problem =
				isAxiosError(err) && err.response?.status === 404 ? m.lists_unknown() : m.join_failed();
		}
	});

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
	const change = (changes: Parameters<typeof playLists.change>[1]) =>
		run(async () => show((await playLists.change(uuid, changes)).data));

	const recordings = $derived(list?.recordings ?? []);
	const put = (next: MediaStore[]) =>
		run(async () => {
			const order = next.map((r) => r.uuid);
			const { data } = await playLists.order(uuid, order);
			if (list) show({ ...list, ...data, recordings: next });
		});
	const move = (at: number, by: 1 | -1) => {
		const next = [...recordings];
		next.splice(at + by, 0, ...next.splice(at, 1));
		return put(next);
	};

	const playable = $derived(
		list?.recordings.filter(
			(r) => r.upload && !r.warning && /^(audio|video)\//.test(r.file_extension)
		) ?? []
	);
	const play = (): void =>
		playInRow(playable.map((r) => ({ uuid: r.uuid, name: r.name, group: r.group.id })));

	async function remove(): Promise<void> {
		if (!list) return;
		const gone = list;
		failed = false;
		try {
			await playLists.remove(uuid);
			await goto(resolve('lists'));
			offerUndo(m.lists_deleted(), async () => {
				const { data } = await playLists.create(
					gone.name,
					gone.recordings.map((r) => r.uuid)
				);
				await goto(resolve(`lists/${data.uuid}`));
			});
		} catch {
			failed = true;
		}
	}
	const link = $derived(`${window.location.origin}${resolve('')}lists/${uuid}`);
</script>

<svelte:head><title>{list?.name ?? m.lists_title()}</title></svelte:head>

<div class="mx-auto max-w-xl px-4 py-6 font-body">
	{#if problem}
		<p role="alert">{problem}</p>
	{:else if !list}
		<p>{m.activity_loading()}</p>
	{:else}
		{#if list.mine}
			<a href={resolve('lists')} class="underline">&larr; {m.lists_title()}</a>
		{:else}
			<p>{m.lists_by({ name: list.by })}</p>
		{/if}
		<h1 class="mt-2 break-words">{list.name}</h1>
		{#if playable.length}
			<button class="btn btn-main mt-4" onclick={play}>▶ {m.queue_play_all()}</button>
		{/if}
		{#if failed}<p role="alert" class="mt-3 text-red-700">{m.join_failed()}</p>{/if}

		{#if list.recordings.length === 0}
			<p class="mt-6">{m.lists_empty()}</p>
		{:else}
			<ol class="my-4">
				{#each list.recordings as r, at (r.uuid)}
					<RecordingRow recording={r} href={resolve(`groups/${r.group.id}/media/${r.uuid}`)}>
						{#if list.mine}
							<div class="ml-20 mt-1 flex gap-2">
								<button
									class="btn"
									disabled={busy || at === 0}
									aria-label={m.exedit_up({ name: r.name })}
									onclick={() => void move(at, -1)}
								>
									↑
								</button>
								<button
									class="btn"
									disabled={busy || at === recordings.length - 1}
									aria-label={m.exedit_down({ name: r.name })}
									onclick={() => void move(at, 1)}
								>
									↓
								</button>
								<button
									class="btn"
									disabled={busy}
									aria-label={m.lists_out({ name: r.name })}
									onclick={() => void put(recordings.filter((other) => other !== r))}
								>
									✕
								</button>
							</div>
						{/if}
					</RecordingRow>
				{/each}
			</ol>
		{/if}

		{#if list.mine}
			<div class="tools mt-6">
				<details>
					<summary>{m.lists_share()}</summary>
					<p class="mb-3">{m.lists_share_note()}</p>
					{#if list.is_shared}
						<LinkToShare
							{link}
							label={m.labels_code({ name: list.name })}
							title={list.name}
							text={list.name}
							{busy}
							onstop={() => void change({ is_shared: false })}
						>
							{#snippet children()}{/snippet}
						</LinkToShare>
					{:else}
						<button class="btn" disabled={busy} onclick={() => void change({ is_shared: true })}>
							{m.lists_share_start()}
						</button>
					{/if}
				</details>
				{#if playable.length}<RadioProgramme {list} onchange={show} />{/if}
				<details>
					<summary>{m.lists_name()}</summary>
					<form
						class="flex flex-wrap items-end gap-3"
						onsubmit={(e: SubmitEvent) => {
							e.preventDefault();
							void change({ name: name.trim() });
						}}
					>
						<input
							aria-label={m.lists_name()}
							bind:value={name}
							required
							maxlength="120"
							class="field min-w-0 flex-1"
						/>
						<button class="btn" disabled={busy || !name.trim()}>{m.edit_save()}</button>
					</form>
					<button class="mt-4 py-2 text-red-700 underline" onclick={() => void remove()}>
						{m.lists_delete()}
					</button>
				</details>
			</div>
		{/if}
	{/if}
</div>
