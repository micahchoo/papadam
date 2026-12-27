<script lang="ts">
	import { kindName } from '$lib/note-kinds';
	import DOMPurify from 'dompurify';
	import { annotations as annoApi, mediaRelation, MAX_REPLY_DEPTH } from '$lib/api';
	import type { Annotation, Tag } from '$lib/api';
	import { isAuthenticated, canAdd, canChange, defaultQuality, dateLocale } from '$lib/stores';
	import AnnotationMedia from '$lib/components/primitives/AnnotationMedia.svelte';
	import * as m from '$lib/i18n/messages';
	import EditAnnotationModal from '$lib/components/EditAnnotationModal.svelte';
	import ExportButton from '$lib/components/ExportButton.svelte';
	import TagEditor from '$lib/components/TagEditor.svelte';
	import MediaRefCard from '$lib/components/MediaRefCard.svelte';

	interface Props {
		annotations?: Annotation[];
		onPlaySnippet?: (start: number, end: number) => void;
		formatTime?: (s: number) => string;
		onAnnotationDeleted?: (id: number) => void;
		onAnnotationUpdated?: (updated: Annotation) => void;
	}

	const {
		annotations = [],
		onPlaySnippet = () => undefined,
		formatTime = defaultFormatTime,
		onAnnotationDeleted,
		onAnnotationUpdated
	}: Props = $props();

	/** Map UIConfig quality to HLS.js startLevel for annotation media. */
	const hlsStartLevel = $derived(
		$defaultQuality === 'low' ? 0 : $defaultQuality === 'high' ? Infinity : -1
	);

	function defaultFormatTime(seconds: number): string {
		if (isNaN(seconds)) return '00:00';
		const mins = Math.floor(seconds / 60);
		const secs = Math.floor(seconds % 60);
		return `${String(mins).padStart(2, '0')}:${String(secs).padStart(2, '0')}`;
	}

	function getTimeParts(mediaTarget: string): [number, number] | null {
		try {
			const clean = mediaTarget.replace(/\s+/g, '').replace(/^t=/, '');
			const match = clean.match(/^(\d{2}):(\d{2}),(\d{2}):(\d{2})$/);
			if (match) {
				const [, g1, g2, g3, g4] = match;
				if (g1 && g2 && g3 && g4)
					return [parseInt(g1) * 60 + parseInt(g2), parseInt(g3) * 60 + parseInt(g4)];
			}
			const parts = clean.split(',').map(Number);
			const [p0, p1] = parts;
			if (parts.length === 2 && p0 !== undefined && p1 !== undefined && !isNaN(p0) && !isNaN(p1))
				return [p0, p1];
		} catch {
			/* fall through */
		}
		return null;
	}

	// Separate root annotations from replies
	const rootAnnotations = $derived(
		annotations
			.filter((a) => a.reply_to === null)
			.map((a) => ({ ...a, timeParts: getTimeParts(a.media_target) }))
	);

	// Index prop-supplied replies by parent id (O(1) lookup)
	const repliesByParent = $derived(
		annotations.reduce<Record<number, Annotation[]>>((acc, a) => {
			if (a.reply_to !== null) {
				(acc[a.reply_to] ??= []).push(a);
			}
			return acc;
		}, {})
	);

	// Locally posted replies (appended after successful POST — not yet in the prop)
	let localReplies = $state<Record<number, Annotation[]>>({});

	// Lazy-loaded replies from API
	let fetchedReplies = $state<Record<number, Annotation[]>>({});
	let fetchingReplies = $state<Record<number, boolean>>({});
	let fetchReplyError = $state<Record<number, string>>({});
	let expandedThreads = $state<Set<number>>(new Set());

	function allRepliesFor(parentId: number): Annotation[] {
		return [
			...(repliesByParent[parentId] ?? []),
			...(fetchedReplies[parentId] ?? []),
			...(localReplies[parentId] ?? [])
		];
	}

	async function loadReplies(annotationId: number, uuid: string) {
		if (expandedThreads.has(annotationId)) {
			// Toggle off
			expandedThreads = new Set([...expandedThreads].filter((id) => id !== annotationId));
			return;
		}
		expandedThreads = new Set([...expandedThreads, annotationId]);

		// If already have prop-supplied or fetched replies, don't re-fetch
		if ((repliesByParent[annotationId]?.length ?? 0) > 0 || (fetchedReplies[annotationId]?.length ?? 0) > 0) return;

		fetchingReplies = { ...fetchingReplies, [annotationId]: true };
		fetchReplyError = { ...fetchReplyError, [annotationId]: '' };
		try {
			const { data } = await mediaRelation.replies(uuid);
			fetchedReplies = { ...fetchedReplies, [annotationId]: data };
			// Recursively fetch one more level (reply-to-replies)
			for (const reply of data) {
				try {
					const { data: grandchildren } = await mediaRelation.replies(reply.uuid);
					if (grandchildren.length > 0) {
						fetchedReplies = { ...fetchedReplies, [reply.id]: grandchildren };
						expandedThreads = new Set([...expandedThreads, reply.id]);
					}
				} catch {
					// Non-critical — grandchildren load failure is acceptable
				}
			}
		} catch {
			fetchReplyError = { ...fetchReplyError, [annotationId]: "Couldn't load replies" };
		} finally {
			fetchingReplies = { ...fetchingReplies, [annotationId]: false };
		}
	}

	async function retryReplies(annotationId: number, uuid: string) {
		expandedThreads = new Set([...expandedThreads].filter((id) => id !== annotationId));
		fetchReplyError = { ...fetchReplyError, [annotationId]: '' };
		await loadReplies(annotationId, uuid);
	}

	// Reply form state — one open form at a time
	let expandedReplyFor = $state<number | null>(null);
	let replyText = $state('');
	let submittingReply = $state(false);
	let replyError = $state('');

	function toggleReplyForm(annotationId: number) {
		if (expandedReplyFor === annotationId) {
			expandedReplyFor = null;
		} else {
			expandedReplyFor = annotationId;
			replyText = '';
			replyError = '';
		}
	}

	async function handleReply(annotation: Annotation) {
		if (!replyText.trim()) return;
		submittingReply = true;
		replyError = '';
		try {
			const { data: newReply } = await mediaRelation.createReply(annotation.uuid, {
				annotation_text: replyText.trim()
			});
			localReplies = {
				...localReplies,
				[annotation.id]: [...(localReplies[annotation.id] ?? []), newReply]
			};
			replyText = '';
			expandedReplyFor = null;
		} catch {
			replyError = m.reply_failed();
		} finally {
			submittingReply = false;
		}
	}

	let deleteError = $state<Record<number, string>>({});

	async function deleteAnno(annotation: Annotation) {
		deleteError = { ...deleteError, [annotation.id]: '' };
		try {
			await annoApi.delete(annotation.uuid);
			onAnnotationDeleted?.(annotation.id);
		} catch {
			deleteError = { ...deleteError, [annotation.id]: m.note_delete_failed() };
		}
	}

	// ── Tag management ──────────────────────────────────────────────────────
	function showTags(annotation: Annotation, updated: Annotation): void {
		annotation.tags = updated.tags;
		onAnnotationUpdated?.(updated);
	}

	// ── Edit annotation ─────────────────────────────────────────────────────
	let editModalFor = $state<Annotation | null>(null);
	let showEditModal = $state(false);

	function openEditModal(annotation: Annotation) {
		editModalFor = annotation;
		showEditModal = true;
	}

	// Clear editModalFor when modal closes (e.g. Cancel)
	$effect(() => {
		if (!showEditModal) {
			editModalFor = null;
		}
	});

	function formatDate(iso: string): string {
		return new Date(iso).toLocaleDateString($dateLocale, {
			day: 'numeric',
			month: 'short',
			year: 'numeric'
		});
	}
</script>

<div class="annotation-viewer">
	{#if rootAnnotations.length > 0}
		<ul class="space-y-0">
			{#each rootAnnotations as annotation}
				{@render annotationThread(annotation, 0)}
			{/each}
		</ul>
	{:else}
		<p class="py-6 font-body text-sm text-gray-400">{m.media_no_annotations()}</p>
	{/if}
</div>

{#snippet annotationThread(annotation: Annotation & { timeParts?: [number, number] | null }, depth: number, parentAuthor?: string)}
	{@const mayTag = $canAdd(annotation.group ?? -1)}
	<li
		class="border-l-2 py-3 pl-4"
		class:border-gray-300={depth === 0}
		class:border-gray-200={depth > 0}
		class:ml-0={depth === 0}
		style:margin-left="{depth * 1.5}rem"
	>
		<!-- Type badge + meta -->
		<div class="flex items-baseline gap-2">
			<span class="font-body text-xs font-medium uppercase tracking-wider text-gray-500">
				{kindName(annotation.annotation_type)}
			</span>
			{#if depth > 0}
				<span class="font-body text-xs text-gray-400">
					replying{#if parentAuthor} to {parentAuthor}{/if}
				</span>
			{/if}
		</div>

		{#if annotation.media_target && annotation.timeParts}
			<p class="mt-1 font-body text-xs text-gray-500">
				<span
					class="cursor-pointer underline decoration-dotted"
					role="button"
					tabindex="0"
					onclick={() => {
						const p = annotation.timeParts;
						if (p) onPlaySnippet(p[0], p[1]);
					}}
					onkeydown={(e) => {
						const p = annotation.timeParts;
						if (e.key === 'Enter' && p) onPlaySnippet(p[0], p[1]);
					}}
				>
					{formatTime(annotation.timeParts[0])}&ndash;{formatTime(annotation.timeParts[1])}
				</span>
			</p>
		{:else}
			<p class="mt-1 font-body text-xs text-gray-400">{m.note_bad_time()}</p>
		{/if}

		<!-- Media-type body -->
		{#if annotation.annotation_type === 'image' && annotation.annotation_image}
			<img
				src={annotation.annotation_image}
				alt={m.note_kind_image()}
				class="mt-2 max-w-full border border-gray-200"
			/>
		{:else if annotation.annotation_type === 'audio' && annotation.annotation_audio}
			<AnnotationMedia src={annotation.annotation_audio} mediaType="audio" noteId={annotation.uuid} hlsStartLevel={hlsStartLevel} />
		{:else if annotation.annotation_type === 'video' && annotation.annotation_video}
			<AnnotationMedia src={annotation.annotation_video} mediaType="video" noteId={annotation.uuid} hlsStartLevel={hlsStartLevel} />
		{:else if annotation.annotation_type === 'media_ref' && annotation.media_ref_uuid}
			<MediaRefCard uuid={annotation.media_ref_uuid} />
		{/if}

		{#if annotation.annotation_text || annotation.annotation_type === 'text'}
			<div class="mt-2 font-body text-sm leading-relaxed text-gray-800">
				{@html DOMPurify.sanitize(annotation.annotation_text || m.note_empty())}
			</div>
		{/if}

		<!-- Tags -->
		<TagEditor
			tags={annotation.tags}
			canEdit={mayTag}
			onadd={async (name: string) => showTags(annotation, (await annoApi.addTag(annotation.uuid, name)).data)}
			onremove={async (tag: Tag) => showTags(annotation, (await annoApi.removeTag(annotation.uuid, tag.id)).data)}
		/>

		<p class="mt-1 font-body text-xs text-gray-400">
			{annotation.created_by?.username ?? m.person_unknown()}
			{#if depth > 0}
				&middot; {formatDate(annotation.created_at)}
			{/if}
		</p>

		<div class="mt-2 flex flex-wrap gap-x-4 gap-y-2">
			{#if depth < MAX_REPLY_DEPTH}
				<button
					class="font-body text-xs text-gray-500 hover:underline"
					onclick={() => toggleReplyForm(annotation.id)}
				>
					{expandedReplyFor === annotation.id ? m.members_cancel() : m.reply_button()}
				</button>
				{#if allRepliesFor(annotation.id).length === 0 && !expandedThreads.has(annotation.id)}
					<button
						class="font-body text-xs text-gray-500 hover:underline"
						onclick={() => void loadReplies(annotation.id, annotation.uuid)}
					>
						{m.reply_show()}
					</button>
				{/if}
			{/if}
			{#if $isAuthenticated}
				<ExportButton kind="annotation" id={annotation.uuid} class="font-body text-xs text-gray-500 hover:underline" />
			{/if}
			{#if $canChange(annotation.group ?? -1, annotation.created_by?.id)}
				<button
					class="font-body text-xs text-gray-500 hover:underline"
					onclick={() => void openEditModal(annotation)}
					aria-label={m.note_edit_title()}
				>
					{m.media_menu_edit()}
				</button>
				<button
					class="font-body text-xs text-red-500 hover:underline"
					onclick={() => void deleteAnno(annotation)}
				>
					{m.media_menu_delete()}
				</button>
			{/if}
		</div>
		{#if deleteError[annotation.id]}
			<p class="mt-1 font-body text-xs text-red-600">{deleteError[annotation.id]}</p>
		{/if}

		<!-- Loading / error for lazy replies -->
		{#if fetchingReplies[annotation.id]}
			<p class="mt-2 font-body text-xs text-gray-400">{m.activity_loading()}</p>
		{/if}
		{#if fetchReplyError[annotation.id]}
			<p class="mt-2 font-body text-xs text-red-500">
				{fetchReplyError[annotation.id]}
				<button
					class="ml-2 underline"
					onclick={() => void retryReplies(annotation.id, annotation.uuid)}
				>{m.activity_again()}</button>
			</p>
		{/if}

		<!-- Inline reply form -->
		{#if depth < MAX_REPLY_DEPTH && expandedReplyFor === annotation.id}
			<div class="mt-3">
				{#if replyError}
					<p class="mb-2 font-body text-xs text-red-600">{replyError}</p>
				{/if}
				<textarea
					bind:value={replyText}
					rows="2"
					placeholder={m.reply_write()}
					class="w-full border border-gray-300 px-3 py-2 font-body text-sm focus:outline-none focus:ring-1 focus:ring-gray-400"
				></textarea>
				<button
					onclick={() => void handleReply(annotation)}
					disabled={submittingReply}
					class="mt-1 border border-gray-900 px-3 py-1 font-body text-sm hover:bg-gray-900 hover:text-white disabled:opacity-50"
				>
					{submittingReply ? m.upload_sending() : m.reply_send()}
				</button>
			</div>
		{/if}

		<!-- Recursive children (capped to prevent runaway recursion on malformed data) -->
		{#if depth < MAX_REPLY_DEPTH && allRepliesFor(annotation.id).length > 0}
			<ul class="mt-3 space-y-0">
				{#each allRepliesFor(annotation.id) as reply}
					{@render annotationThread({ ...reply, timeParts: getTimeParts(reply.media_target) }, depth + 1, annotation.created_by?.username)}
				{/each}
			</ul>
		{/if}
	</li>
{/snippet}

{#if editModalFor}
	<EditAnnotationModal
		annotation={editModalFor}
		bind:showModal={showEditModal}
		onSaved={(updated: Annotation) => {
			onAnnotationUpdated?.(updated);
			editModalFor = null;
		}}
	/>
{/if}
