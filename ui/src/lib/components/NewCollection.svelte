<script lang="ts">
	import { groups } from '#lib/api.ts';
	import type { Group } from '#lib/api.ts';
	import * as m from '#lib/i18n/messages.js';

	const { onmade }: { onmade: (group: Group) => void } = $props();

	let open = $state(false);
	let name = $state('');
	let description = $state('');
	let isPublic = $state(true);
	let busy = $state(false);
	let failed = $state(false);

	async function make(e: SubmitEvent): Promise<void> {
		e.preventDefault();
		if (!name.trim()) return;
		busy = true;
		failed = false;
		try {
			const { data } = await groups.create({
				name: name.trim(),
				description: description.trim(),
				is_public: isPublic
			});
			onmade(data);
		} catch {
			failed = true;
		} finally {
			busy = false;
		}
	}
</script>

{#if open}
	<form class="card my-6 p-5 font-body" onsubmit={make}>
		<h2>{m.set_new_collection()}</h2>
		<label class="my-3 block">
			{m.upload_name()}
			<input bind:value={name} required maxlength="100" class="field mt-1 w-full" />
		</label>
		<label class="mb-3 block">
			{m.table_description()}
			<textarea bind:value={description} rows="2" class="field mt-1 w-full"></textarea>
		</label>
		<label class="mb-4 flex items-center gap-3">
			<input type="checkbox" bind:checked={isPublic} class="h-5 w-5" />
			{m.set_public()}
		</label>
		{#if failed}<p role="alert" class="mb-3 text-red-700">{m.set_not_saved()}</p>{/if}
		<div class="flex gap-3">
			<button class="btn btn-main" disabled={busy}>
				{busy ? m.set_storing() : m.edit_save()}
			</button>
			<button type="button" class="btn" onclick={() => (open = false)}>{m.members_cancel()}</button>
		</div>
	</form>
{:else}
	<button class="btn my-6" onclick={() => (open = true)}>+ {m.set_new_collection()}</button>
{/if}
