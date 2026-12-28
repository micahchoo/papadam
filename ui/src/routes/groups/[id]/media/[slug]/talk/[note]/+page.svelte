<script lang="ts">
	import Picture from '#lib/components/Picture.svelte';
	import { onMount, tick } from 'svelte';
	import DOMPurify from 'dompurify';
	import { resolve } from '$app/paths';
	import { page } from '$app/state';
	import { annotations, archive } from '#lib/api.ts';
	import type { Annotation } from '#lib/api.ts';
	import AnnotationMedia from '#lib/components/primitives/AnnotationMedia.svelte';
	import { inOrder } from '#lib/talk.ts';
	import * as m from '#lib/i18n/messages.js';

	const recording = $derived(page.params['slug'] ?? '');
	const back = $derived(resolve(`groups/${page.params['id'] ?? ''}/media/${recording}`));

	let name = $state('');
	let talk = $state<Annotation[] | null>(null);
	let failed = $state(false);
	/** The note that speaks now */
	let speaks = $state<string | null>(null);

	const voice = (note: Annotation): string | null => note.annotation_audio ?? note.annotation_video;
	const spoken = $derived((talk ?? []).filter(voice));

	async function load(): Promise<void> {
		failed = false;
		try {
			const [notes, media] = await Promise.all([
				annotations.byMedia(recording),
				archive.get(recording)
			]);

			talk = inOrder(notes.data, page.params['note'] ?? '');
			name = media.data.name;
		} catch {
			failed = true;
		}
	}
	onMount(load);

	async function speak(uuid: string | null): Promise<void> {
		speaks = uuid;
		await tick();
		if (uuid)
			document.getElementById(uuid)?.scrollIntoView({ block: 'center', behavior: 'smooth' });
	}

	const next = (uuid: string): string | null =>
		spoken[spoken.findIndex((n) => n.uuid === uuid) + 1]?.uuid ?? null;
</script>

<svelte:head><title>{m.talk_title({ name })}</title></svelte:head>

<div class="mx-auto max-w-2xl px-4 py-6 font-body">
	<a href={back} class="underline">&larr; {name || m.back_button()}</a>
	{#if failed}
		<p role="alert" class="mt-4 text-red-700">
			{m.news_failed()}
			<button class="underline" onclick={() => void load()}>{m.activity_again()}</button>
		</p>
	{:else if !talk}
		<p class="mt-4 text-gray-600">{m.activity_loading()}</p>
	{:else if talk.length === 0}
		<p class="mt-4">{m.talk_gone()}</p>
	{:else}
		<h1 class="mt-3 font-heading text-3xl font-bold tracking-tight">{m.talk_title({ name })}</h1>
		{#if spoken.length}
			<button
				class="btn btn-main mt-4 text-lg"
				onclick={() => void speak(speaks ? null : (spoken[0]?.uuid ?? null))}
			>
				{speaks ? `■ ${m.talk_stop()}` : `▶ ${m.talk_play()}`}
			</button>
		{/if}
		<ol class="mt-4">
			{#each talk as note (note.uuid)}
				{const src = $derived(voice(note))}
				<li
					id={note.uuid}
					aria-current={speaks === note.uuid || undefined}
					class="border-l-4 py-3 pl-4 {speaks === note.uuid
						? 'border-brand-primary bg-gray-100'
						: 'border-line'}"
				>
					<p class="font-bold">{note.created_by?.username ?? m.person_unknown()}</p>
					{#if note.annotation_image}<Picture
							src={note.annotation_image}
							alt={m.note_kind_image()}
							class="mt-2 max-w-full"
						/>{/if}
					{#if note.annotation_text}
						<!-- eslint-disable-next-line svelte/no-at-html-tags -->
						<div class="mt-1 break-words text-lg">
							{@html DOMPurify.sanitize(note.annotation_text)}
						</div>
					{/if}
					{#if src}
						{#key speaks === note.uuid}
							<AnnotationMedia
								{src}
								mediaType={note.annotation_video ? 'video' : 'audio'}
								name={note.created_by?.username ?? m.person_unknown()}
								noteId={note.uuid}
								autoplay={speaks === note.uuid}
								onended={() => {
									if (speaks === note.uuid) void speak(next(note.uuid));
								}}
							/>
						{/key}
					{/if}
				</li>
			{/each}
		</ol>
	{/if}
</div>
