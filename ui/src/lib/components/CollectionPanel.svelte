<script lang="ts">
	import { groups } from '#lib/api.ts';
	import type { Group } from '#lib/api.ts';
	import QuestionsPanel from '#lib/components/QuestionsPanel.svelte';
	import * as m from '#lib/i18n/messages.js';
	import { dateLocale } from '#lib/stores.ts';

	/** For the keeper: the name and the rules of one collection, and its end */
	const { group, onchange }: { group: Group; onchange: (group: Group) => void } = $props();

	const start = () => ({
		name: group.name,
		description: group.description,
		is_public: group.is_public,
		is_active: group.is_active,
		delete_wait_for: group.delete_wait_for
	});
	let form = $state(start());
	let busy = $state(false);
	let failed = $state(false);
	let saved = $state(false);
	let asking = $state(false);

	async function run(work: () => Promise<{ data: Group }>): Promise<void> {
		busy = true;
		failed = saved = false;
		try {
			onchange((await work()).data);
			form = start();
			saved = true;
			asking = false;
		} catch {
			failed = true;
		} finally {
			busy = false;
		}
	}
	const ends = $derived(
		group.delete_at &&
			new Date(group.delete_at).toLocaleDateString($dateLocale, { dateStyle: 'medium' })
	);
</script>

{#if !group.is_active}
	<div class="card my-4 p-4 font-body">
		<p class="text-red-700">{ends ? m.settings_erase_on({ date: ends }) : m.settings_closed()}</p>
		<button
			class="btn mt-3"
			disabled={busy}
			onclick={() => void run(() => groups.update(group.id, { is_active: true }))}
		>
			{m.settings_reopen()}
		</button>
	</div>
{/if}

<details class="my-4 font-body">
	<summary class="cursor-pointer">{m.collection_edit()}</summary>
	<form
		class="mt-3"
		onsubmit={(e: SubmitEvent) => {
			e.preventDefault();
			void run(() =>
				groups.update(group.id, {
					...form,
					name: form.name.trim(),
					description: form.description.trim()
				})
			);
		}}
	>
		<label class="mb-3 block">
			{m.upload_name()}
			<input bind:value={form.name} required maxlength="100" class="field mt-1 w-full" />
		</label>
		<label class="mb-3 block">
			{m.table_description()}
			<textarea bind:value={form.description} rows="2" class="field mt-1 w-full"></textarea>
		</label>
		<label class="mb-3 flex items-center gap-3">
			<input type="checkbox" bind:checked={form.is_public} class="h-5 w-5" />
			{m.set_public()}
		</label>
		<label class="flex items-center gap-3">
			<input type="checkbox" bind:checked={form.is_active} class="h-5 w-5" />
			{m.settings_open()}
		</label>
		<p class="mb-3 text-gray-600">{m.settings_open_note()}</p>
		<label class="mb-3 block">
			{m.settings_wait()}
			<input
				type="number"
				min="0"
				max="365"
				required
				bind:value={form.delete_wait_for}
				class="field mt-1 block w-28"
			/>
		</label>
		<button class="btn btn-main" disabled={busy}>
			{busy ? m.set_storing() : m.edit_save()}
		</button>
	</form>
	<QuestionsPanel {group} {onchange} />

	{#if !group.delete_at}
		{#if asking}
			<p class="mb-3 mt-6">
				{m.settings_delete_ask({
					name: group.name,
					days: String(Math.max(7, group.delete_wait_for))
				})}
			</p>
			<div class="flex gap-3">
				<button
					class="btn btn-warn"
					disabled={busy}
					onclick={() => void run(() => groups.delete(group.id))}
				>
					{m.delete_confirm()}
				</button>
				<button class="btn" onclick={() => (asking = false)}>{m.members_cancel()}</button>
			</div>
		{:else}
			<button class="mt-6 py-2 text-red-700 underline" onclick={() => (asking = true)}>
				{m.delete_confirm()}
			</button>
		{/if}
	{/if}
</details>
{#if failed}<p role="alert" class="text-red-700">{m.set_not_saved()}</p>{/if}
{#if saved}<p role="status" class="text-green-800">{m.set_saved()}</p>{/if}
