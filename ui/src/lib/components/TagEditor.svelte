<script lang="ts">
	import { tags as tagsApi } from '#lib/api.ts';
	import type { Tag } from '#lib/api.ts';
	import * as m from '#lib/i18n/messages.js';

	interface Props {
		tags: Tag[];
		canEdit: boolean;
		/** Both must reject when the server refuses, so that this can say so. */
		onadd: (name: string) => Promise<void>;
		onremove: (tag: Tag) => Promise<void>;
	}
	const { tags, canEdit, onadd, onremove }: Props = $props();

	// The lint parser does not know this rune yet; svelte-check does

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
			<span class="chip">
				<span class="px-2 py-1">{tag.name}</span>
				{#if canEdit}
					<button
						disabled={busy}
						class="px-2 py-1 text-gray-600 hover:bg-gray-200 hover:text-red-700"
						aria-label={m.tags_remove({ name: tag.name })}
						onclick={() => void run(() => onremove(tag))}
					>
						&times;
					</button>
				{/if}
			</span>
		{/each}
		{#if canEdit && !adding}
			<button class="btn" onclick={() => void open()}>
				{m.tags_add()}
			</button>
		{:else if canEdit}
			<form
				class="flex gap-2"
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
					class="field w-36"
				/>
				<datalist id={listId}>
					{#each known as tag (tag.id)}<option value={tag.name}></option>{/each}
				</datalist>
				<button type="submit" disabled={busy} class="btn btn-main">
					{m.tags_save()}
				</button>
			</form>
		{/if}
	</div>
	{#if error}<p role="alert" class="mt-1 font-body text-sm text-red-700">{error}</p>{/if}
{/if}
