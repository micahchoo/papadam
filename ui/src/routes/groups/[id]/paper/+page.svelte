<script lang="ts">
	import { onMount } from 'svelte';
	import { resolve } from '$app/paths';
	import { page } from '$app/state';
	import { archive } from '#lib/api.ts';
	import type { FileProof, MediaStore, SpokenLine } from '#lib/api.ts';
	import { clock } from '#lib/clock.ts';
	import QrCode from '#lib/components/QrCode.svelte';
	import { plainText } from '#lib/exhibit-steps.ts';
	import * as m from '#lib/i18n/messages.js';
	import { dateLocale } from '#lib/stores.ts';
	import { whenText } from '#lib/when.ts';

	/** The browser makes the PDF: it has the letters of every language */
	interface Item {
		recording: MediaStore;
		proof: FileProof | null;
		words: SpokenLine[];
	}
	const groupId = $derived(page.params['id'] ?? '');
	const wanted = $derived((page.url.searchParams.get('of') ?? '').split(',').filter(Boolean));

	let items = $state.raw<Item[]>([]);
	let status = $state<'loading' | 'ready' | 'failed'>('loading');
	let title = $state('');
	let by = $state('');
	let text = $state('');

	/** A paper with a hole would look complete, so one that fails stops it all */
	onMount(async () => {
		try {
			const found: Item[] = [];
			for (const uuid of wanted) {
				const [recording, proof, words] = await Promise.all([
					archive.get(uuid),
					archive.proof(uuid),
					archive.words(uuid)
				]);
				found.push({ recording: recording.data, proof: proof.data.proof, words: words.data });
			}
			items = found;
			status = found.length ? 'ready' : 'failed';
		} catch {
			status = 'failed';
		}
	});

	const day = (at: string): string =>
		new Date(at).toLocaleDateString($dateLocale, { dateStyle: 'long' });
	const site = `${window.location.origin}${resolve('')}`;
	const isOpen = ({ recording: r }: Item): boolean => r.is_public && r.group.is_public;
	const closed = $derived(items.filter((i) => !isOpen(i)).length);
	const pictureOf = ({ recording: r }: Item): string =>
		(r.file_extension.startsWith('image/') ? r.upload : r.cover) ?? '';

	const factsOf = ({ recording: r }: Item): [string, string][] =>
		(
			[
				[m.paper_speaks(), r.speaker],
				[m.paper_where(), r.place],
				[m.paper_when(), r.happened ? whenText(r.happened, $dateLocale) : ''],
				[m.paper_added(), day(r.created_at)],
				[m.paper_agreed(), r.consent_at ? day(r.consent_at) : '']
			] as [string, string | undefined][]
		).flatMap(([name, value]): [string, string][] => (value ? [[name, value]] : []));
</script>

<svelte:head><title>{title || m.proof_paper()}</title></svelte:head>

<div class="mx-auto max-w-3xl px-4 py-6 font-body print:max-w-none print:p-0">
	<div class="mb-6 print:hidden">
		<a href={resolve(`groups/${groupId}/choose`)} class="underline">&larr; {m.choose_title()}</a>
		<h1 class="mt-3">{m.proof_paper()}</h1>
		<p class="mt-2">{m.proof_paper_how()}</p>
		{#if status === 'loading'}
			<p class="mt-4">{m.activity_loading()}</p>
		{:else if status === 'failed'}
			<p role="alert" class="mt-4 text-red-700">{m.recording_failed()}</p>
		{:else}
			<label class="mt-4 block">
				{m.paper_name()}
				<input bind:value={title} maxlength="200" class="field mt-1 block w-full" />
			</label>
			<label class="mt-4 block">
				{m.paper_by()}
				<input bind:value={by} maxlength="200" class="field mt-1 block w-full" />
			</label>
			<label class="mt-4 block">
				{m.paper_text()}
				<textarea bind:value={text} rows="3" maxlength="3000" class="field mt-1 block w-full"
				></textarea>
			</label>
			{#if closed}
				<p class="mt-4 font-semibold text-red-700">
					⚠ {m.paper_private({ count: String(closed) })}
				</p>
			{/if}
			<button class="btn btn-main mt-4" disabled={!title.trim()} onclick={() => window.print()}>
				{m.booklet_print()}
			</button>
		{/if}
	</div>

	{#if status === 'ready'}
		<article class="bg-white p-6 text-black print:p-0">
			<header class="mb-6 border-b-2 border-black pb-6">
				<h1 class="break-words">{title || '…'}</h1>
				{#if by}<p class="mt-2 text-lg">{by}</p>{/if}
				<p class="mt-2">
					{m.paper_made({
						day: day(new Date().toISOString()),
						name: items[0]?.recording.group.name ?? ''
					})}
				</p>
				{#if text}<p class="mt-4 whitespace-pre-line text-lg">{text}</p>{/if}
				<h2 class="mt-6">{m.paper_list()}</h2>
				<ol class="ml-6 mt-2 list-decimal">
					{#each items as { recording: r } (r.uuid)}
						<li class="break-words">
							{[r.name, r.speaker, r.place].filter(Boolean).join(' · ')}
						</li>
					{/each}
				</ol>
			</header>
			{#each items as item, i (item.recording.uuid)}
				{const r = $derived(item.recording)}
				{const picture = $derived(pictureOf(item))}
				<section class="mb-8 border-b border-gray-400 pb-6">
					<div class="break-inside-avoid">
						<h2 class="break-words text-2xl">{i + 1}. {r.name}</h2>
						<dl class="mt-3">
							{#each factsOf(item) as [name, value] (name)}
								<div class="flex flex-wrap gap-x-2">
									<dt class="font-semibold">{name}:</dt>
									<dd class="min-w-0 break-words">{value}</dd>
								</div>
							{/each}
						</dl>
					</div>
					{#if picture}<img
							src={picture}
							alt=""
							class="mt-3 max-h-96 max-w-full break-inside-avoid object-contain"
						/>{/if}
					{#if r.description}<p class="mt-3 whitespace-pre-line break-words">
							{plainText(r.description)}
						</p>{/if}
					{#if /^(audio|video)\//.test(r.file_extension)}
						<h3 class="mt-4 font-semibold">{m.paper_words()}</h3>
						{#each item.words as line (line.start)}
							<p class="mt-1 break-words">
								<span class="text-sm text-gray-700">{clock(line.start)}</span>
								{line.text}
							</p>
						{:else}
							<p class="mt-1">{m.paper_no_words()}</p>
						{/each}
					{/if}
					<div class="mt-4 flex break-inside-avoid items-center gap-4">
						{#if isOpen(item)}
							<div class="w-24 shrink-0">
								<QrCode
									text="{site}groups/{r.group.id}/media/{r.uuid}"
									label={m.labels_code({ name: r.name })}
								/>
							</div>
						{/if}
						<div class="min-w-0 text-sm">
							{#if !item.proof?.sha256}
								<p>{m.paper_no_print()}</p>
							{:else if item.proof.state === 'good'}
								<p>{m.paper_print({ day: day(item.proof.since) })}</p>
								<code class="block break-all">{item.proof.sha256}</code>
							{:else}
								<p class="font-bold">⚠ {m.paper_changed()}</p>
							{/if}
						</div>
					</div>
				</section>
			{/each}
			<section class="break-inside-avoid">
				<h2>{m.paper_check()}</h2>
				<p class="mt-2">{m.paper_check_how()}</p>
				<p class="mt-16 border-t border-black pt-2">{m.paper_sign()}</p>
			</section>
		</article>
	{/if}
</div>
