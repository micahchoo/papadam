<script lang="ts">
	import { partOf } from '#lib/note-time.ts';
	import { spotOf, targetOf } from '#lib/spot.ts';
	import { annotations as annoApi } from '#lib/api.ts';
	import type { Annotation, AnnotationType } from '#lib/api.ts';
	import * as m from '#lib/i18n/messages.js';
	import {
		allowedAnnotationTypes,
		timeRangeInputMode,
		selectedMediaDuration,
		playbackPosition
	} from '#lib/stores.ts';

	interface Props {
		annotation: Annotation;
		showModal: boolean;
		onSaved?: (updated: Annotation) => void;
	}

	let { annotation, showModal = $bindable(), onSaved }: Props = $props();

	let editText = $state('');
	let editStart = $state(0);
	let editEnd = $state(0);
	let kind = $state<AnnotationType>('text');
	let files = $state<FileList | null>(null);
	let submitting = $state(false);
	let errorMsg = $state('');
	let loading = $state(true);
	let freshAnnotation = $state<Annotation | null>(null);

	const KIND_NAMES: Record<AnnotationType, () => string> = {
		text: m.note_kind_text,
		image: m.note_kind_image,
		audio: m.note_kind_audio,
		video: m.note_kind_video,
		media_ref: m.note_kind_media_ref
	};
	const hasFile = $derived(kind === 'image' || kind === 'audio' || kind === 'video');
	const sameKind = $derived(kind === freshAnnotation?.annotation_type);
	/** What this collection allows, and what the note already is. A link needs a
	 * recording to be chosen, which this window cannot do. */
	const kinds = $derived(
		(Object.keys(KIND_NAMES) as AnnotationType[]).filter(
			(k) =>
				k === freshAnnotation?.annotation_type ||
				(k !== 'media_ref' && $allowedAnnotationTypes.includes(k))
		)
	);

	const duration = $derived($selectedMediaDuration ?? 100);

	// Load fresh data on open
	$effect(() => {
		if (showModal) {
			loading = true;
			errorMsg = '';
			files = null;
			annoApi
				.get(annotation.uuid)
				.then(({ data }) => {
					freshAnnotation = data;
					kind = data.annotation_type;
					editText = data.annotation_text;
					parseTimeRange(data.media_target);
				})
				.catch(() => {
					// Fall back to prop data
					freshAnnotation = annotation;
					kind = annotation.annotation_type;
					editText = annotation.annotation_text;
					parseTimeRange(annotation.media_target);
				})
				.finally(() => {
					loading = false;
				});
		}
	});

	function parseTimeRange(target: string) {
		const part = partOf(target);
		if (part) [editStart, editEnd] = part;
	}

	function formatTime(s: number): string {
		const mins = Math.floor(s / 60);
		const sc = Math.floor(s % 60);
		return `${String(mins).padStart(2, '0')}:${String(sc).padStart(2, '0')}`;
	}

	function parseTimestamp(s: string): number | null {
		const match = /^(\d{1,2}):(\d{2})$/.exec(s.trim());
		if (!match?.[1] || !match[2]) return null;
		const mins = parseInt(match[1], 10);
		const secs = parseInt(match[2], 10);
		if (secs >= 60) return null;
		return mins * 60 + secs;
	}

	async function handleSubmit() {
		if (!freshAnnotation) return;
		const file = hasFile ? files?.[0] : undefined;
		if (hasFile && !sameKind && !file) {
			errorMsg = m.note_edit_file_needed();
			return;
		}
		submitting = true;
		errorMsg = '';
		try {
			const formData = new FormData();
			formData.append('annotation_text', editText);
			// A note on a picture has no time, and its place stays
			const { media_target } = freshAnnotation;
			formData.append(
				'media_target',
				targetOf(
					spotOf(media_target),
					partOf(media_target) || !spotOf(media_target) ? [editStart, editEnd] : null
				)
			);
			if (!sameKind) formData.append('annotation_type', kind);
			if (file) formData.append(`annotation_${kind}`, file);
			const { data: updated } = await annoApi.update(freshAnnotation.uuid, formData);
			onSaved?.(updated);
			showModal = false;
		} catch {
			errorMsg = m.note_edit_failed();
		} finally {
			submitting = false;
		}
	}
</script>

{#if showModal}
	<div
		class="fixed inset-0 z-50 flex items-center justify-center bg-black/50"
		role="dialog"
		aria-modal="true"
		aria-label={m.note_edit_title()}
	>
		<div
			class="max-h-full w-full max-w-md overflow-y-auto border border-gray-200 bg-white p-6 shadow-lg"
		>
			{#if loading}
				<p class="font-body text-sm text-gray-500">{m.note_edit_loading()}</p>
			{:else if freshAnnotation}
				<h2 class="font-heading text-xl font-bold">{m.note_edit_title()}</h2>
				<label class="mt-4 block font-body text-sm font-medium">
					{m.note_edit_kind()}
					<select
						bind:value={kind}
						onchange={() => (files = null)}
						class="mt-1 block w-full border border-gray-300 bg-white px-3 py-2"
					>
						{#each kinds as k (k)}<option value={k}>{KIND_NAMES[k]()}</option>{/each}
					</select>
				</label>
				{#if hasFile}
					{#key kind}
						<label class="mt-3 block font-body text-sm font-medium">
							{sameKind ? m.note_edit_file_keep() : m.note_edit_file()}
							<input type="file" accept="{kind}/*" bind:files class="mt-1 block w-full" />
						</label>
					{/key}
				{/if}

				<!-- Time range respects timeRangeInputMode -->
				{#if $timeRangeInputMode === 'tap'}
					<div class="mt-4">
						<p class="mb-2 font-body text-sm font-medium">{m.note_edit_time()}</p>
						<div class="flex items-center gap-3">
							<button
								onclick={() => {
									editStart = $playbackPosition;
									if (editStart > editEnd) editEnd = editStart;
								}}
								class="rounded bg-green-100 px-3 py-1 font-body text-sm text-green-800 hover:bg-green-200"
							>
								{m.note_edit_set_start({ time: formatTime(editStart) })}
							</button>
							<button
								onclick={() => {
									editEnd = Math.min($playbackPosition, duration);
									if (editEnd < editStart) editStart = editEnd;
								}}
								class="rounded bg-red-100 px-3 py-1 font-body text-sm text-red-800 hover:bg-red-200"
							>
								{m.note_edit_set_end({ time: formatTime(editEnd) })}
							</button>
						</div>
					</div>
				{:else if $timeRangeInputMode === 'timestamp'}
					<div class="mt-4">
						<p class="mb-2 font-body text-sm font-medium">{m.note_edit_time()} (MM:SS)</p>
						<div class="flex items-center gap-3">
							<label class="font-body text-sm" for="edit-ts-start">{m.note_edit_start()}</label>
							<input
								id="edit-ts-start"
								type="text"
								placeholder="00:00"
								value={formatTime(editStart)}
								oninput={(e) => {
									const v = parseTimestamp(e.currentTarget.value);
									if (v !== null) {
										editStart = v;
										if (v > editEnd) editEnd = v;
									}
								}}
								class="w-24 border p-1 font-mono text-sm"
							/>
							<label class="font-body text-sm" for="edit-ts-end">{m.note_edit_end()}</label>
							<input
								id="edit-ts-end"
								type="text"
								placeholder="00:00"
								value={formatTime(editEnd)}
								oninput={(e) => {
									const v = parseTimestamp(e.currentTarget.value);
									if (v !== null) {
										const c = Math.min(v, duration);
										editEnd = c;
										if (c < editStart) editStart = c;
									}
								}}
								class="w-24 border p-1 font-mono text-sm"
							/>
						</div>
					</div>
				{:else}
					<div class="mt-4">
						<label class="mb-1 block font-body text-sm font-medium" for="edit-start">
							{m.note_edit_start()} ({formatTime(editStart)})
						</label>
						<input
							id="edit-start"
							type="range"
							min="0"
							max={duration}
							step="0.1"
							bind:value={editStart}
							class="w-full"
						/>
						<label class="mb-1 mt-2 block font-body text-sm font-medium" for="edit-end">
							{m.note_edit_end()} ({formatTime(editEnd)})
						</label>
						<input
							id="edit-end"
							type="range"
							min="0"
							max={duration}
							step="0.1"
							bind:value={editEnd}
							class="w-full"
						/>
					</div>
				{/if}

				<!-- Tags (read-only display — editing via AnnotationViewer chips) -->
				{#if freshAnnotation.tags.length > 0}
					<div class="mt-3 flex flex-wrap gap-1">
						{#each freshAnnotation.tags as tag}
							<span class="bg-gray-100 px-2 py-0.5 font-body text-xs text-gray-600">
								{tag.name}
							</span>
						{/each}
					</div>
				{/if}

				<div class="mt-4">
					<label class="mb-1 block font-body text-sm font-medium" for="edit-anno-text">
						{m.note_edit_text()}
					</label>
					<textarea
						id="edit-anno-text"
						bind:value={editText}
						rows="4"
						class="w-full border border-gray-300 px-3 py-2 font-body text-sm focus:outline-none focus:ring-1 focus:ring-gray-400"
					></textarea>
				</div>

				{#if errorMsg}
					<p role="alert" class="mt-2 font-body text-sm text-red-600">{errorMsg}</p>
				{/if}

				<div class="mt-4 flex justify-end gap-3">
					<button
						class="border border-gray-300 px-4 py-2 font-body text-sm hover:bg-gray-100 disabled:opacity-50"
						disabled={submitting}
						onclick={() => (showModal = false)}
					>
						{m.note_edit_cancel()}
					</button>
					<button
						class="border border-gray-900 px-4 py-2 font-body text-sm hover:bg-gray-900 hover:text-white disabled:opacity-50"
						disabled={submitting}
						onclick={() => void handleSubmit()}
					>
						{submitting ? m.note_edit_saving() : m.note_edit_save()}
					</button>
				</div>
			{/if}
		</div>
	</div>
{/if}
