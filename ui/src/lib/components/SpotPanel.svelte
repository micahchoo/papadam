<script lang="ts">
	import { annotations as annoApi } from '#lib/api.ts';
	import type { Annotation } from '#lib/api.ts';
	import HoldToAnswer from '#lib/components/HoldToAnswer.svelte';
	import AnnotationMedia from '#lib/components/primitives/AnnotationMedia.svelte';
	import * as m from '#lib/i18n/messages.js';
	import { WaitsInOutbox } from '#lib/outbox.ts';
	import { plainWords } from '#lib/plain-words.ts';
	import { spotOf, targetOf } from '#lib/spot.ts';
	import type { Spot } from '#lib/spot.ts';
	import { playbackPosition } from '#lib/stores.ts';

	interface Props {
		recordingUuid: string;
		notes: Annotation[];
		mayAdd: boolean;
		/** A video has a time, a picture has none */
		timed: boolean;
		pointing: boolean;
		drawn: Spot | null;
		chosen: string;
		/** The video must stand still while the person points */
		onpoint: () => void;
		onadd: (note: Annotation) => void;
	}
	let {
		recordingUuid,
		notes,
		mayAdd,
		timed,
		pointing = $bindable(),
		drawn = $bindable(),
		chosen = $bindable(),
		onpoint,
		onadd
	}: Props = $props();

	/** In a video the place shows for so many seconds */
	const SHOWN = 3;

	let person = $state(false);
	let from = $state(0);
	let text = $state('');
	let busy = $state(false);
	let failed = $state(false);

	const people = $derived(notes.filter((n) => n.names_person && spotOf(n.media_target)));
	const open = $derived(notes.find((n) => n.uuid === chosen && spotOf(n.media_target)) ?? null);
	const target = $derived(targetOf(drawn, timed ? [from, from + SHOWN] : null));

	function start(who: boolean): void {
		onpoint();
		person = who;
		from = $playbackPosition;
		text = '';
		failed = false;
		drawn = null;
		chosen = '';
		pointing = true;
	}
	function stop(): void {
		pointing = false;
		drawn = null;
	}
	function added(note: Annotation): void {
		stop();
		onadd(note);
		chosen = note.uuid;
	}

	async function write(e: SubmitEvent): Promise<void> {
		e.preventDefault();
		const form = new FormData();
		form.append('media_reference_id', recordingUuid);
		form.append('annotation_type', 'text');
		form.append('annotation_text', text.trim().replace(/&/g, '&amp;').replace(/</g, '&lt;'));
		form.append('media_target', target);
		if (person) form.append('names_person', 'true');
		busy = true;
		failed = false;
		try {
			added((await annoApi.create(form)).data);
		} catch (err) {
			// In the outbox it is safe, and the bar at the top shows it
			if (err instanceof WaitsInOutbox) stop();
			else failed = true;
		} finally {
			busy = false;
		}
	}
</script>

<div class="my-3 font-body">
	{#if people.length}
		<p>
			{m.spot_people()}
			{#each people as p (p.uuid)}
				<button
					class="m-1 border px-3 py-2 {p.uuid === chosen
						? 'border-gray-900 bg-gray-900 text-white'
						: 'border-gray-400 hover:bg-gray-100'}"
					aria-pressed={p.uuid === chosen}
					onclick={() => (chosen = p.uuid === chosen ? '' : p.uuid)}
				>
					{plainWords(p.annotation_text) || m.spot_spoken()}
				</button>
			{/each}
		</p>
	{/if}
	{#if open}
		<div class="mt-2 border-l-4 border-gray-900 py-1 pl-3" role="status">
			{#if open.annotation_text}<p class="break-words text-lg">
					{plainWords(open.annotation_text)}
				</p>{/if}
			{#if open.annotation_audio}{#key open.uuid}<AnnotationMedia
						src={open.annotation_audio}
						mediaType="audio"
						noteId={open.uuid}
					/>{/key}{/if}
			{#if open.created_by}<p class="text-sm text-gray-600">{open.created_by.username}</p>{/if}
		</div>
	{/if}
	{#if mayAdd && !pointing}
		<div class="mt-2 flex flex-wrap gap-2">
			<button
				class="border border-gray-900 px-4 py-3 hover:bg-gray-900 hover:text-white"
				onclick={() => start(false)}
			>
				◯ {m.spot_thing()}
			</button>
			<button
				class="border border-gray-900 px-4 py-3 hover:bg-gray-900 hover:text-white"
				onclick={() => start(true)}
			>
				☺ {m.spot_person()}
			</button>
		</div>
	{:else if pointing}
		<div class="mt-2 border-2 border-gray-900 p-3">
			{#if !drawn}
				<p role="status" class="text-lg">{m.spot_how()}</p>
			{:else}
				<p role="status" class="text-lg">{person ? m.spot_who() : m.spot_here()}</p>
				<HoldToAnswer
					{recordingUuid}
					{target}
					more={person ? { names_person: 'true' } : {}}
					onstart={onpoint}
					onend={() => undefined}
					onanswer={added}
				/>
				<form class="flex gap-2" onsubmit={(e: SubmitEvent) => void write(e)}>
					<input
						bind:value={text}
						maxlength={person ? 100 : 2000}
						aria-label={person ? m.spot_who() : m.spot_here()}
						class="min-w-0 grow border border-gray-400 px-3 py-2"
					/>
					<button
						class="bg-brand-primary px-4 py-2 text-white disabled:opacity-50"
						disabled={busy || !text.trim()}
					>
						{m.note_add()}
					</button>
				</form>
				{#if failed}<p role="alert" class="mt-2 text-red-700">{m.note_failed()}</p>{/if}
			{/if}
			<button class="mt-2 px-1 py-2 underline" onclick={stop}>{m.members_cancel()}</button>
		</div>
	{/if}
</div>
