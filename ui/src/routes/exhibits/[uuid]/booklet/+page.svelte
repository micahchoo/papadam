<script lang="ts">
	import { onMount } from 'svelte';
	import { resolve } from '$app/paths';
	import { page } from '$app/state';
	import { exhibits } from '#lib/api.ts';
	import type { Exhibit } from '#lib/api.ts';
	import QrCode from '#lib/components/QrCode.svelte';
	import { nameOfStep, plainText, stepsOf } from '#lib/exhibit-steps.ts';
	import type { Step } from '#lib/exhibit-steps.ts';
	import * as m from '#lib/i18n/messages.js';

	/** The browser makes the PDF: it has the letters of every language */
	const uuid = $derived(page.params['uuid'] ?? '');

	let exhibit = $state<Exhibit | null>(null);
	let steps = $state<Step[]>([]);
	let failed = $state(false);

	onMount(async () => {
		try {
			const { data } = await exhibits.get(uuid);
			steps = (await stepsOf(data.blocks)).filter((s) => s.recording ?? s.note);
			exhibit = data;
		} catch {
			failed = true;
		}
	});

	const site = $derived(`${window.location.origin}${resolve('')}`);
	/** A code that opens "not found" for a reader is worse than no code */
	const codeOf = ({ recording: r }: Step): string =>
		r?.is_public && r.group.is_public ? `${site}groups/${r.group.id}/media/${r.uuid}` : '';

	const pictureOf = ({ recording: r, note }: Step): string =>
		(r ? (r.file_extension.startsWith('image/') ? r.upload : r.cover) : note?.annotation_image) ??
		'';
</script>

<svelte:head><title>{exhibit?.title ?? m.booklet_title()}</title></svelte:head>

<div class="mx-auto max-w-3xl px-4 py-6 font-body print:max-w-none print:p-0">
	<div class="mb-8 print:hidden">
		<a href={resolve(`exhibits/${uuid}`)} class="text-sm underline">
			&larr; {exhibit?.title ?? m.back_button()}
		</a>

		<h1 class="mt-2 font-heading text-3xl font-black tracking-tight">{m.booklet_title()}</h1>

		{#if failed}
			<p role="alert" class="mt-4 text-red-700">{m.exhibit_gone()}</p>
		{:else if !exhibit}
			<p class="mt-4 text-gray-600">{m.activity_loading()}</p>
		{:else}
			<p class="mt-2 text-gray-700">{m.booklet_how()}</p>
			<button class="mt-4 bg-brand-primary px-6 py-3 text-white" onclick={() => window.print()}>
				{m.booklet_print()}
			</button>
		{/if}
	</div>

	{#if exhibit}
		<article class="bg-white p-6 text-black print:p-0">
			<header class="mb-8 break-after-avoid border-b-2 border-black pb-6">
				<h1 class="break-words font-heading text-5xl font-black">{exhibit.title}</h1>
				<p class="mt-4 whitespace-pre-line text-lg">{exhibit.description}</p>
				{#if exhibit.is_public}<div class="mt-4 w-32">
						<QrCode
							text="{site}exhibits/{exhibit.uuid}"
							label={m.labels_code({ name: exhibit.title })}
						/>
					</div>{/if}
			</header>
			{#each steps as step (step.block.id)}
				{const code = $derived(codeOf(step))}
				{const picture = $derived(pictureOf(step))}
				<section class="mb-8 break-inside-avoid border-b border-gray-400 pb-6">
					<h2 class="break-words font-heading text-2xl font-bold">{nameOfStep(step)}</h2>
					{#if step.recording?.speaker}<p>{step.recording.speaker}</p>{/if}
					{#if step.recording?.warning}<p class="mt-2 font-bold">⚠ {step.recording.warning}</p>{/if}
					<!-- Not later when it comes near: paper has no "near" -->
					{#if picture && !step.recording?.warning}<img
							src={picture}
							alt=""
							class="mt-3 max-h-96 max-w-full object-contain"
						/>{/if}
					{#if step.recording?.description}<p class="mt-3 whitespace-pre-line">
							{plainText(step.recording.description)}
						</p>{/if}
					{#if step.block.caption}<p class="mt-3 whitespace-pre-line italic">
							{step.block.caption}
						</p>{/if}
					{#if code}
						<div class="mt-3 flex items-center gap-4">
							<div class="w-28 shrink-0">
								<QrCode text={code} label={m.labels_code({ name: nameOfStep(step) })} />
							</div>
							<p class="text-sm">{m.labels_scan()}</p>
						</div>
					{:else if step.recording}<p class="mt-3 text-sm print:hidden">
							{m.booklet_closed()}
						</p>{/if}
				</section>
			{/each}
		</article>
	{/if}
</div>
