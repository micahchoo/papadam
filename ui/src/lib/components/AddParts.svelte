<script lang="ts">
	import { onDestroy, onMount } from 'svelte';
	import { annotations, archive } from '#lib/api.ts';
	import type { Annotation, MediaStore } from '#lib/api.ts';
	import { plainText } from '#lib/exhibit-steps.ts';
	import * as m from '#lib/i18n/messages.js';

	/** Finds a recording of the collection, or one of its notes, for an exhibit */
	const {
		groupId,
		busy,
		onadd
	}: {
		groupId: number;
		busy: boolean;
		onadd: (what: { media: string } | { note: string }) => void;
	} = $props();

	let search = $state('');
	let found = $state<MediaStore[]>([]);
	let more = $state(false);
	let status = $state<'loading' | 'ready' | 'failed'>('loading');
	let pageNumber = 1;
	let asked = 0;
	let timer: ReturnType<typeof setTimeout> | undefined;
	let notes = $state<Record<string, Annotation[] | 'loading' | 'failed'>>({});

	async function load(next = 1): Promise<void> {
		const turn = ++asked;
		status = 'loading';
		try {
			const words = search.trim();
			const { data } = await archive.list({
				searchFrom: 'selected_collections',
				searchCollections: String(groupId),
				page: next,
				page_size: 20,
				...(words ? { search: words, searchWhere: 'name' as const } : {})
			});
			if (turn !== asked) return;
			pageNumber = next;
			found = next === 1 ? data.results : [...found, ...data.results];
			more = data.next !== null;
			status = 'ready';
		} catch {
			if (turn === asked) status = 'failed';
		}
	}
	onMount(() => void load());
	onDestroy(() => clearTimeout(timer));

	function typed(): void {
		clearTimeout(timer);
		timer = setTimeout(() => void load(), 300);
	}

	async function openNotes(uuid: string): Promise<void> {
		if (Array.isArray(notes[uuid])) return;
		notes[uuid] = 'loading';
		try {
			notes[uuid] = (await annotations.byMedia(uuid)).data;
		} catch {
			notes[uuid] = 'failed';
		}
	}
	const button = 'shrink-0 border border-gray-900 px-4 py-2 disabled:opacity-50';
</script>

<input
	type="search"
	bind:value={search}
	oninput={typed}
	aria-label={m.exedit_find()}
	placeholder={m.exedit_find()}
	class="w-full border border-gray-300 bg-white px-3 py-2.5"
/>
<ul class="mt-3 divide-y divide-gray-300">
	{#each found as r (r.uuid)}
		<li class="py-3">
			<div class="flex items-center justify-between gap-3">
				<span class="min-w-0 break-words">{r.name}</span>
				<button
					type="button"
					disabled={busy}
					class={button}
					aria-label="{m.exedit_put()}: {r.name}"
					onclick={() => onadd({ media: r.uuid })}
				>
					+ {m.exedit_put()}
				</button>
			</div>
			<details
				ontoggle={(e: Event) => {
					if ((e.currentTarget as HTMLDetailsElement).open) void openNotes(r.uuid);
				}}
			>
				<summary class="cursor-pointer py-2 text-sm underline">{m.exedit_notes()}</summary>
				{#if notes[r.uuid] === 'failed'}<p role="alert" class="text-red-700">
						{m.collection_failed()}
					</p>
				{:else if notes[r.uuid] === 'loading' || !notes[r.uuid]}<p>{m.activity_loading()}</p>
				{:else}
					{#each notes[r.uuid] as Annotation[] as note (note.uuid)}
						<div class="flex items-center justify-between gap-3 py-1 pl-4">
							<span class="min-w-0 break-words text-sm">
								{{ text: '', image: '🖼 ', audio: '🔊 ', video: '🎞 ' }[
									note.annotation_type as string
								] ?? ''}{plainText(note.annotation_text)}
							</span>
							<button
								type="button"
								disabled={busy}
								class={button}
								onclick={() => onadd({ note: note.uuid })}
							>
								+ {m.exedit_put()}
							</button>
						</div>
					{:else}<p class="text-sm text-gray-600">{m.exedit_no_notes()}</p>{/each}
				{/if}
			</details>
		</li>
	{/each}
</ul>
{#if status === 'loading'}<p>{m.activity_loading()}</p>
{:else if status === 'failed'}<p role="alert" class="text-red-700">{m.collection_failed()}</p>
{:else if more}<button
		type="button"
		class="mt-3 {button}"
		onclick={() => void load(pageNumber + 1)}
	>
		{m.search_more()}
	</button>
{:else if found.length === 0}<p class="text-gray-600">{m.collection_none()}</p>{/if}
