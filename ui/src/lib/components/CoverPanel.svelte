<script lang="ts">
	import { archive } from '#lib/api.ts';
	import type { MediaStore } from '#lib/api.ts';
	import * as m from '#lib/i18n/messages.js';

	const {
		recording,
		onchange
	}: { recording: MediaStore; onchange: (changed: MediaStore) => void } = $props();

	let busy = $state(false);
	let failed = $state(false);

	async function change(work: () => Promise<MediaStore>): Promise<void> {
		busy = true;
		failed = false;
		try {
			onchange(await work());
		} catch {
			failed = true;
		} finally {
			busy = false;
		}
	}

	function choose(e: Event & { currentTarget: HTMLInputElement }): void {
		const photo = e.currentTarget.files?.[0];
		e.currentTarget.value = '';
		if (photo) void change(async () => (await archive.setCover(recording.uuid, photo)).data);
	}

	const remove = (): Promise<void> =>
		change(async () => {
			await archive.removeCover(recording.uuid);
			return { ...recording, cover: null };
		});
</script>

<div class="mt-3 flex flex-wrap items-center gap-3 font-body text-sm">
	<label
		class={[
			'cursor-pointer border border-gray-900 px-4 py-2 focus-within:ring hover:bg-gray-900 hover:text-white',
			busy && 'opacity-50'
		]}
	>
		{#if busy}{m.edit_saving()}{:else}{recording.cover ? m.cover_change() : m.cover_add()}{/if}
		<input type="file" accept="image/*" class="sr-only" disabled={busy} onchange={choose} />
	</label>
	{#if recording.cover && !busy}
		<button class="underline" onclick={() => void remove()}>{m.cover_remove()}</button>
	{/if}
	{#if failed}<p role="alert" class="text-red-700">{m.cover_failed()}</p>{/if}
</div>
