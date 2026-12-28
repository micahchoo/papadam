<script lang="ts">
	import { onMount } from 'svelte';
	import { resolve } from '$app/paths';
	import { savedSearches } from '#lib/api.ts';
	import type { SavedSearch } from '#lib/api.ts';
	import * as m from '#lib/i18n/messages.js';

	/** What the page shows now; empty when there is nothing to keep */
	const { query }: { query: string } = $props();

	let saved = $state<SavedSearch[]>([]);
	let naming = $state(false);
	let name = $state('');
	let failed = $state(false);

	onMount(async () => {
		// Without the list the search itself still works: no message
		saved = await savedSearches.list().then(
			(r) => r.data,
			() => []
		);
	});

	const isSaved = $derived(saved.some((s) => s.query === query));

	async function save(e: SubmitEvent): Promise<void> {
		e.preventDefault();
		failed = false;
		try {
			const { data } = await savedSearches.save(name.trim(), query);
			saved = [...saved.filter((s) => s.id !== data.id), data].sort((a, b) =>
				a.name.localeCompare(b.name)
			);
			naming = false;
			name = '';
		} catch {
			failed = true;
		}
	}

	async function forget(search: SavedSearch): Promise<void> {
		failed = false;
		try {
			await savedSearches.remove(search.id);
			saved = saved.filter((s) => s.id !== search.id);
		} catch {
			failed = true;
		}
	}
</script>

{#if saved.length}
	<section class="mt-5" aria-label={m.saved_title()}>
		<p>{m.saved_title()}</p>
		<ul class="mt-1 flex flex-wrap gap-2">
			{#each saved as s (s.id)}
				<li
					class="flex border {s.query === query ? 'border-gray-900 font-bold' : 'border-gray-400'}"
				>
					<a href={resolve(`search?${s.query}`)} class="px-3 py-2 hover:bg-gray-100">{s.name}</a>

					<button
						class="border-l border-gray-300 px-3 py-2"
						aria-label={m.saved_forget({ name: s.name })}
						onclick={() => void forget(s)}
					>
						✕
					</button>
				</li>
			{/each}
		</ul>
	</section>
{/if}
{#if naming}
	<form class="mt-4 flex flex-wrap items-end gap-2" onsubmit={save}>
		<label class="min-w-0 flex-1">
			{m.saved_name()}
			<input
				bind:value={name}
				required
				maxlength="80"
				class="mt-1 block w-full border border-gray-500 bg-white px-3 py-2"
			/>
		</label>
		<button
			class="bg-brand-primary px-5 py-2.5 text-white disabled:opacity-50"
			disabled={!name.trim()}
		>
			{m.saved_keep()}
		</button>
		<button type="button" class="px-3 py-2.5 underline" onclick={() => (naming = false)}>
			{m.members_cancel()}
		</button>
	</form>
{:else if query && !isSaved}
	<button class="mt-4 underline" onclick={() => (naming = true)}>{m.saved_button()}</button>
{/if}
{#if failed}<p role="alert" class="mt-2 text-red-700">{m.join_failed()}</p>{/if}
