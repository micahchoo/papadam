<script lang="ts">
	import { tags as tagsApi } from '$lib/api';
	import type { Tag } from '$lib/api';
	import * as m from '$lib/i18n/messages';

	interface Props {
		tags: Tag[];
		canEdit: boolean;
		/** Both must reject when the server refuses, so that this can say so. */
		onadd: (name: string) => Promise<void>;
		onremove: (tag: Tag) => Promise<void>;
	}
	const { tags, canEdit, onadd, onremove }: Props = $props();

	// The lint parser does not know this rune yet; svelte-check does
	// eslint-disable-next-line @typescript-eslint/no-unsafe-assignment, @typescript-eslint/no-unsafe-call
	const listId = $props.id();
	let adding = $state(false);
	let name = $state('');
	let known = $state<Tag[]>([]);
	let busy = $state(false);
	let error = $state('');

	async function open(): Promise<void> {
		adding = true;
		try {
			known = (await tagsApi.list()).data;
		} catch {
			// Only the suggestions are missing; a person can still type a tag
		}
	}

	async function run(action: () => Promise<void>): Promise<void> {
		busy = true;
		error = '';
		try {
			await action();
			name = '';
		} catch {
			error = m.tags_error();
		} finally {
			busy = false;
		}
	}
</script>

{#if tags.length > 0 || canEdit}
	<div class="mt-2 flex flex-wrap items-center gap-2 font-body text-sm">
		{#each tags as tag (tag.id)}
			<span class="inline-flex items-center bg-gray-100 text-gray-700">
				<span class="px-2 py-1">{tag.name}</span>
				{#if canEdit}
					<button
						disabled={busy}
						class="px-2 py-1 text-gray-600 hover:bg-gray-200 hover:text-red-700"
						aria-label={m.tags_remove({ name: tag.name })}
						onclick={() => void run(() => onremove(tag))}>&times;</button
					>
				{/if}
			</span>
		{/each}
		{#if canEdit && !adding}
			<button class="border border-gray-400 px-2 py-1 hover:bg-gray-100" onclick={() => void open()}>
				{m.tags_add()}
			</button>
		{:else if canEdit}
			<form
				class="flex"
				onsubmit={(e) => {
					e.preventDefault();
					if (name.trim()) void run(() => onadd(name.trim()));
				}}
			>
				<input
					type="text"
					list={listId}
					aria-label={m.tags_name()}
					placeholder={m.tags_name()}
					bind:value={name}
					class="w-36 border border-gray-400 bg-white px-2 py-1"
				/>
				<datalist id={listId}>
					{#each known as tag (tag.id)}<option value={tag.name}></option>{/each}
				</datalist>
				<button type="submit" disabled={busy} class="bg-brand-primary px-3 py-1 text-white disabled:opacity-50">
					{m.tags_save()}
				</button>
			</form>
		{/if}
	</div>
	{#if error}<p role="alert" class="mt-1 font-body text-sm text-red-700">{error}</p>{/if}
{/if}
