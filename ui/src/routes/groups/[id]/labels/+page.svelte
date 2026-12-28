<script lang="ts">
	import { onMount } from 'svelte';
	import { resolve } from '$app/paths';
	import { page } from '$app/state';
	import { groups } from '#lib/api.ts';
	import type { Group, MediaStore } from '#lib/api.ts';
	import QrCode from '#lib/components/QrCode.svelte';
	import * as m from '#lib/i18n/messages.js';
	import { allRecordings } from '#lib/keep.ts';

	const groupId = $derived(Number(page.params['id'] ?? 0));

	let group = $state<Group | null>(null);
	let recordings = $state<MediaStore[]>([]);
	let status = $state<'loading' | 'ready' | 'failed'>('loading');
	let left = $state<string[]>([]);

	/** A code that opens "not found" for a visitor is worse than no code */
	const open = $derived(group?.is_public ? recordings.filter((r) => r.is_public) : []);
	const chosen = $derived(open.filter((r) => !left.includes(r.uuid)));

	onMount(async () => {
		try {
			[group, recordings] = await Promise.all([
				groups.get(groupId).then((r) => r.data),
				allRecordings(groupId)
			]);
			status = 'ready';
		} catch {
			status = 'failed';
		}
	});

	const address = (r: MediaStore): string =>
		`${window.location.origin}${resolve('')}groups/${groupId}/media/${r.uuid}`;

	function toggle(uuid: string): void {
		left = left.includes(uuid) ? left.filter((other) => other !== uuid) : [...left, uuid];
	}
</script>

<svelte:head><title>{m.labels_title()}</title></svelte:head>

<div class="mx-auto max-w-4xl px-4 py-6 font-body print:max-w-none print:p-0">
	<div class="print:hidden">
		<a href={resolve(`groups/${groupId}`)} class="text-sm underline">
			&larr; {group?.name ?? m.back_button()}
		</a>

		<h1 class="mt-2 font-heading text-3xl font-black tracking-tight">{m.labels_title()}</h1>

		{#if status === 'loading'}
			<p class="mt-4 text-gray-600">{m.activity_loading()}</p>
		{:else if status === 'failed'}
			<p role="alert" class="mt-4 text-red-700">{m.collection_failed()}</p>
		{:else if open.length === 0}
			<p class="mt-4">{m.labels_none()}</p>
		{:else}
			<p class="mt-2 text-gray-700">{m.labels_how()}</p>
			<ul class="my-4 space-y-2">
				{#each open as r (r.uuid)}
					<li>
						<label class="flex items-center gap-3 py-1">
							<input
								type="checkbox"
								class="h-5 w-5 shrink-0"
								checked={!left.includes(r.uuid)}
								onchange={() => toggle(r.uuid)}
							/>
							{r.name}
						</label>
					</li>
				{/each}
			</ul>
			<button
				class="mb-8 bg-brand-primary px-6 py-3 text-white disabled:opacity-50"
				disabled={chosen.length === 0}
				onclick={() => window.print()}
			>
				{m.labels_print()}
			</button>
		{/if}
	</div>

	<div class="grid grid-cols-2 gap-4">
		{#each chosen as r (r.uuid)}
			<article
				class="flex break-inside-avoid flex-col items-center border border-gray-900 bg-white p-4 text-center text-black"
			>
				<h2 class="mb-2 font-heading text-lg font-bold leading-tight">{r.name}</h2>
				<QrCode text={address(r)} label={m.labels_code({ name: r.name })} />
				<p class="mt-2 text-sm">{m.labels_scan()}</p>
			</article>
		{/each}
	</div>
</div>
