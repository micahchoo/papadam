<script lang="ts">
	import { resolve } from '$app/paths';
	import { archive } from '#lib/api.ts';
	import type { MediaStore } from '#lib/api.ts';
	import { canAdd, currentUser } from '#lib/stores.ts';
	import * as m from '#lib/i18n/messages.js';

	const { recording, onclose }: { recording: MediaStore; onclose: () => void } = $props();

	const targets = $derived($currentUser?.groups.filter((g) => $canAdd(g.id)) ?? []);
	let target = $state<number | null>(null);
	let withTags = $state(true);
	let withNotes = $state(false);
	let busy = $state(false);
	let error = $state('');
	let copy = $state<MediaStore | null>(null);

	const goesPublic = $derived(
		!recording.group.is_public && (targets.find((g) => g.id === target)?.is_public ?? false)
	);

	async function submit(): Promise<void> {
		if (target === null) return;
		busy = true;
		error = '';
		try {
			copy = (
				await archive.copy(recording.uuid, {
					from_group: recording.group.id,
					to_group: target,
					copy_tags: withTags,
					copy_annotations: withNotes
				})
			).data;
		} catch {
			error = m.error_generic();
		} finally {
			busy = false;
		}
	}
</script>

<svelte:window onkeydown={(e: KeyboardEvent) => e.key === 'Escape' && onclose()} />

<div class="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
	<div
		role="dialog"
		aria-modal="true"
		aria-labelledby="copy-title"
		class="w-full max-w-md bg-white p-6 font-body shadow-md"
	>
		<h2 id="copy-title" class="font-heading text-xl font-bold">{m.copy_title()}</h2>
		{#if copy}
			<p role="status" class="my-4">{m.copy_done({ name: copy.group.name })}</p>

			<a
				href={resolve(`groups/${copy.group.id}/media/${copy.uuid}`)}
				onclick={onclose}
				class="underline"
			>
				{m.copy_open()}
			</a>

			<button onclick={onclose} class="ml-4 px-3 py-2 underline">{m.copy_close()}</button>
		{:else if targets.length === 0}
			<p class="my-4">{m.copy_no_target()}</p>
			<button onclick={onclose} class="underline">{m.copy_close()}</button>
		{:else}
			<form
				onsubmit={(e) => {
					e.preventDefault();
					void submit();
				}}
			>
				<label for="copy-to" class="mt-4 block">{m.copy_to()}</label>
				<select
					id="copy-to"
					required
					bind:value={target}
					class="mt-1 w-full border border-gray-400 bg-white px-3 py-2.5"
				>
					{#each targets as g (g.id)}<option value={g.id}>{g.name}</option>{/each}
				</select>
				{#if goesPublic}<p role="alert" class="mt-2 text-red-700">{m.copy_goes_public()}</p>{/if}
				<label class="mt-4 flex items-center gap-3">
					<input type="checkbox" bind:checked={withTags} class="h-5 w-5" />
					{m.copy_tags()}
				</label>
				<label class="mt-2 flex items-center gap-3">
					<input type="checkbox" bind:checked={withNotes} class="h-5 w-5" />
					{m.copy_notes()}
				</label>
				{#if error}<p role="alert" class="mt-2 text-red-700">{error}</p>{/if}
				<div class="mt-5 flex gap-3">
					<button
						type="submit"
						disabled={busy || target === null}
						class="bg-brand-primary px-5 py-2.5 text-white disabled:opacity-50"
					>
						{m.copy_submit()}
					</button>
					<button type="button" onclick={onclose} class="px-3 py-2 underline">
						{m.members_cancel()}
					</button>
				</div>
			</form>
		{/if}
	</div>
</div>
