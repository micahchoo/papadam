<script lang="ts">
	import { annotations as annoApi } from '#lib/api.ts';
	import type { Annotation, AnnotationType, MediaStore } from '#lib/api.ts';
	import PartField from '#lib/components/PartField.svelte';
	import RecordingPicker from '#lib/components/RecordingPicker.svelte';
	import { kindName } from '#lib/note-kinds.ts';
	import { clockText, partAround, targetText } from '#lib/note-time.ts';
	import type { TimePart } from '#lib/note-time.ts';
	import * as m from '#lib/i18n/messages.js';
	import { WaitsInOutbox } from '#lib/outbox.ts';
	import { allowedAnnotationTypes, playbackPosition, selectedMediaDuration } from '#lib/stores.ts';

	interface Props {
		recording: MediaStore;
		/** The part that the person drew over the sound; while writing, the part of the note */
		part: TimePart | null;
		onadd: (note: Annotation) => void;
		/** The sound must wait while a person writes */
		onstart: () => void;
		onhear: (part: TimePart) => void;
	}
	let { recording, part = $bindable(), onadd, onstart, onhear }: Props = $props();

	/** A picture or a document has no time */
	const timed = $derived(/^(audio|video)\//.test(recording.file_extension));
	const label = $derived(
		!timed
			? m.note_new()
			: part
				? m.note_about_part({ start: clockText(part[0]), end: clockText(part[1]) })
				: m.note_write_at({ time: clockText($playbackPosition) })
	);

	let open = $state(false);
	let text = $state('');
	let kind = $state<AnnotationType>('text');
	let files = $state<FileList | null>(null);
	let linked = $state.raw<MediaStore | null>(null);
	let isQuestion = $state(false);
	let tags = $state('');
	let sending = $state(false);
	let problem = $state('');

	const ACCEPT: Partial<Record<AnnotationType, string>> = {
		image: 'image/*',
		audio: 'audio/*',
		video: 'video/*'
	};

	function begin(): void {
		if (timed) {
			part ??= partAround($playbackPosition, $selectedMediaDuration);
			onstart();
		}
		open = true;
	}

	function forget(): void {
		open = false;
		part = null;
		text = tags = problem = '';
		kind = 'text';
		files = null;
		linked = null;
		isQuestion = false;
	}

	async function send(): Promise<void> {
		const file = files?.[0];
		if (ACCEPT[kind] && !file) return void (problem = m.note_edit_file_needed());
		if (kind === 'media_ref' && !linked) return void (problem = m.note_need_ref());
		if (kind === 'text' && !text.trim()) return void (problem = m.note_write());
		const form = new FormData();
		form.append('media_reference_id', recording.uuid);
		form.append('annotation_type', kind);
		form.append('annotation_text', text.trim());
		if (timed && part) form.append('media_target', targetText(part));
		form.append('tags', tags);
		if (isQuestion) form.append('is_question', 'true');
		if (ACCEPT[kind] && file) form.append(`annotation_${kind}`, file);
		if (kind === 'media_ref' && linked) form.append('media_ref_uuid', linked.uuid);
		sending = true;
		problem = '';
		try {
			onadd((await annoApi.create(form)).data);
			forget();
		} catch (err) {
			// In the outbox it is safe, and the bar at the top shows it
			if (err instanceof WaitsInOutbox) forget();
			else problem = m.note_failed();
		} finally {
			sending = false;
		}
	}
	/** One touch: the words of the last seconds were not clear. A voice can answer. */
	const HEARD = 10;
	let asked = $state<'' | 'busy' | 'done' | 'failed'>('');
	async function ask(): Promise<void> {
		const now = $playbackPosition;
		const form = new FormData();
		form.append('media_reference_id', recording.uuid);
		form.append('annotation_type', 'text');
		form.append('annotation_text', m.asked_what());
		form.append('media_target', targetText(part ?? [Math.max(0, now - HEARD), now]));
		form.append('is_question', 'true');
		asked = 'busy';
		try {
			onadd((await annoApi.create(form)).data);
			asked = 'done';
		} catch (err) {
			asked = err instanceof WaitsInOutbox ? 'done' : 'failed';
		}
	}

	/** The keyboard takes half of a phone: bring the note above it */
	const focus = (field: HTMLElement): void => {
		field.focus({ preventScroll: true });
		field.scrollIntoView?.({ block: 'center' });
	};
</script>

{#if !open}
	<div class="my-3 flex gap-2 font-body">
		<button
			type="button"
			class="flex min-w-0 flex-1 items-center justify-center gap-3 rounded-card border border-line bg-surface px-4 py-4 text-lg font-semibold hover:bg-gray-100"
			onclick={begin}
		>
			<span aria-hidden="true">✎</span>
			{label}
		</button>
		{#if timed}
			<button
				type="button"
				class="flex min-w-0 flex-1 items-center justify-center gap-3 rounded-card border border-line bg-surface px-4 py-4 text-lg font-semibold hover:bg-gray-100"
				disabled={asked === 'busy'}
				onclick={() => void ask()}
			>
				<span aria-hidden="true">?</span>
				{m.asked_what()}
			</button>
		{/if}
		{#if part}
			<button type="button" class="btn" aria-label={m.note_part_forget()} onclick={forget}>
				✕
			</button>
		{/if}
	</div>
	{#if asked === 'done'}<p role="status" class="mb-3 font-body">{m.asked_sent()}</p>{/if}
	{#if asked === 'failed'}<p role="alert" class="mb-3 font-body text-red-700">
			{m.note_failed()}
		</p>{/if}
{:else}
	<section class="card my-3 p-4 font-body" aria-label={m.note_new()}>
		<label class="block font-semibold">
			{m.note_write()}
			<textarea bind:value={text} rows="3" class="field mt-1 w-full font-normal" {@attach focus}
			></textarea>
		</label>
		{#if timed && part}<div class="mt-3">
				<PartField bind:part={() => part ?? [0, 0], (p) => (part = p)} {onhear} />
			</div>{/if}
		<label class="mt-3 flex min-h-11 items-center gap-3">
			<input type="checkbox" bind:checked={isQuestion} class="h-5 w-5" />
			{m.question_ask()}
		</label>
		<details class="mt-1">
			<summary class="cursor-pointer py-2 underline">{m.part_more()}</summary>
			<label class="mt-2 block">
				{m.note_edit_kind()}
				<select bind:value={kind} onchange={() => (files = null)} class="field mt-1 w-full">
					{#each $allowedAnnotationTypes as type (type)}
						<option value={type}>{kindName(type)}</option>
					{/each}
				</select>
			</label>
			{#if ACCEPT[kind]}
				{#key kind}
					<label class="mt-3 block">
						{kindName(kind)}
						<input type="file" accept={ACCEPT[kind]} bind:files class="field mt-1 w-full" />
					</label>
				{/key}
			{:else if kind === 'media_ref'}
				<div class="mt-3">
					{#if linked}
						<p class="chip">{linked.name}</p>
						<button type="button" class="px-3 py-2 underline" onclick={() => (linked = null)}>
							{m.compare_other()}
						</button>
					{:else}
						<RecordingPicker
							label={m.note_link_choose()}
							like={recording.uuid}
							onchoose={(r: MediaStore) => (linked = r)}
						/>
					{/if}
				</div>
			{/if}
			<label class="mt-3 block">
				{m.upload_tags()}
				<input bind:value={tags} placeholder={m.upload_tags_example()} class="field mt-1 w-full" />
			</label>
		</details>
		{#if problem}<p role="alert" class="mt-3 text-red-700">{problem}</p>{/if}
		<div class="mt-3 flex gap-3">
			<button type="button" class="btn btn-main" disabled={sending} onclick={() => void send()}>
				{sending ? m.upload_sending() : m.note_add()}
			</button>
			<button type="button" class="btn" disabled={sending} onclick={forget}>
				{m.members_cancel()}
			</button>
		</div>
	</section>
{/if}
