<script lang="ts">
	import { annotations, archive, mediaRelation, things, toDos } from '#lib/api.ts';
	import type { Bin } from '#lib/api.ts';
	import { dateLocale } from '#lib/stores.ts';
	import * as m from '#lib/i18n/messages.js';

	const { groupId, onrestored }: { groupId: number; onrestored: () => Promise<void> } = $props();

	let bin = $state<Bin | null>(null);
	let failed = $state(false);
	let busy = $state('');
	let error = $state('');

	const items = $derived([
		...(bin?.recordings.map((r) => ({
			uuid: r.uuid,
			name: r.name,
			until: r.delete_at,
			restore: archive.restore
		})) ?? []),
		...(bin?.notes.map((n) => ({
			uuid: n.uuid,
			name: m.bin_note({
				text: plain(n.annotation_text) || new Date(n.created_at).toLocaleDateString($dateLocale)
			}),
			until: n.delete_at,
			restore: annotations.restore
		})) ?? []),
		...(bin?.things.map((t) => ({ ...t, until: t.delete_at, restore: things.restore })) ?? []),
		...(bin?.to_do.map((t) => ({ ...t, until: t.delete_at, restore: toDos.restore })) ?? [])
	]);

	/** Notes are stored as HTML */
	const plain = (html: string): string =>
		(new DOMParser().parseFromString(html, 'text/html').body.textContent ?? '').trim().slice(0, 60);

	async function load(): Promise<void> {
		failed = false;
		try {
			bin = (await mediaRelation.bin(groupId)).data;
		} catch {
			failed = true;
		}
	}

	async function putBack(item: (typeof items)[number]): Promise<void> {
		busy = item.uuid;
		error = '';
		try {
			await item.restore(item.uuid);
			await onrestored();
			await load();
		} catch {
			error = m.undo_failed();
		} finally {
			busy = '';
		}
	}
</script>

<details
	class="mt-4 font-body"
	ontoggle={(e: Event) => {
		if ((e.currentTarget as HTMLDetailsElement).open) void load();
	}}
>
	<summary class="cursor-pointer">{m.bin_title()}</summary>
	{#if failed}
		<p role="alert" class="mt-3 text-red-700">
			{m.bin_failed()}
			<button class="underline" onclick={() => void load()}>{m.activity_again()}</button>
		</p>
	{:else if !bin}
		<p class="mt-3 text-gray-600">{m.activity_loading()}</p>
	{:else if items.length === 0}
		<p class="mt-3 text-gray-600">{m.bin_empty()}</p>
	{:else}
		<ul class="mt-3 divide-y divide-gray-300">
			{#each items as item (item.uuid)}
				<li class="flex flex-wrap items-center justify-between gap-x-4 gap-y-1 py-2">
					<span class="min-w-0 break-words">
						{item.name}
						{#if item.until}
							<span class="block text-sm text-gray-600">
								{m.bin_until({
									date: new Date(item.until).toLocaleDateString($dateLocale, {
										dateStyle: 'medium'
									})
								})}
							</span>
						{/if}
					</span>
					<button class="btn" disabled={busy !== ''} onclick={() => void putBack(item)}>
						{m.bin_restore()}
					</button>
				</li>
			{/each}
		</ul>
		{#if error}<p role="alert" class="mt-2 text-red-700">{error}</p>{/if}
	{/if}
</details>
