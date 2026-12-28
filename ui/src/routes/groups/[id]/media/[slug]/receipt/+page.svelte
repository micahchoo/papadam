<script lang="ts">
	import { onMount } from 'svelte';
	import { resolve } from '$app/paths';
	import { page } from '$app/state';
	import { archive, receipts } from '#lib/api.ts';
	import type { MediaStore } from '#lib/api.ts';
	import QrCode from '#lib/components/QrCode.svelte';
	import * as m from '#lib/i18n/messages.js';
	import { dateLocale } from '#lib/stores.ts';
	import { whenText } from '#lib/when.ts';

	const uuid = $derived(page.params['slug'] ?? '');
	const back = $derived(resolve(`groups/${page.params['id'] ?? ''}/media/${uuid}`));

	let recording = $state.raw<MediaStore | null>(null);
	let key = $state('');
	let failed = $state(false);
	let withdrawn = $state(false);

	async function run(work: () => Promise<void>): Promise<void> {
		failed = false;
		try {
			await work();
		} catch {
			failed = true;
		}
	}
	const make = () =>
		run(async () => {
			key = (await receipts.make(uuid)).data.key;
			withdrawn = false;
		});
	const withdraw = () =>
		run(async () => {
			await receipts.withdraw(uuid);
			key = '';
			withdrawn = true;
		});

	onMount(() =>
		run(async () => {
			recording = (await archive.get(uuid)).data;
			await make();
		})
	);
	const address = $derived(`${window.location.origin}${resolve('')}receipt/${key}`);
</script>

<svelte:head><title>{m.receipt_title()}</title></svelte:head>

<div class="mx-auto max-w-md px-4 py-6 font-body print:p-0">
	<div class="print:hidden">
		<a href="{back}?part=more" class="underline">&larr; {recording?.name ?? m.back_button()}</a>
		<h1 class="mt-3">{m.receipt_title()}</h1>
		<p class="mt-2">{m.receipt_how()}</p>
		{#if failed}<p role="alert" class="mt-3 text-red-700">{m.join_failed()}</p>{/if}
		{#if withdrawn}
			<p role="status" class="mt-3">{m.receipt_withdrawn()}</p>
			<button class="btn mt-3" onclick={() => void make()}>{m.receipt_new()}</button>
		{:else if key}
			<div class="my-4 flex flex-wrap gap-3">
				<button class="btn btn-main" onclick={() => window.print()}>{m.labels_print()}</button>
				<button class="btn btn-warn" onclick={() => void withdraw()}>{m.receipt_withdraw()}</button>
			</div>
		{/if}
	</div>

	{#if recording && key}
		<article
			class="mt-4 flex flex-col items-center border border-gray-900 bg-white p-6 text-center text-black"
		>
			<p class="text-lg">{m.receipt_yours()}</p>
			<h2 class="mt-1 break-words text-2xl">{recording.name}</h2>
			<p class="mb-4 mt-1">
				{[
					recording.speaker,
					recording.happened
						? whenText(recording.happened, $dateLocale)
						: new Date(recording.created_at).toLocaleDateString($dateLocale, {
								dateStyle: 'long'
							}),
					recording.group.name
				]
					.filter(Boolean)
					.join(' · ')}
			</p>
			<QrCode text={address} label={m.receipt_code({ name: recording.name })} />
			<p class="mt-4">{m.receipt_scan()}</p>
			<p class="mt-2 break-all text-sm">{address}</p>
			<p class="mt-4 border-t border-gray-900 pt-3 text-sm">{m.receipt_keep()}</p>
		</article>
	{/if}
</div>
