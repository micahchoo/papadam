<script lang="ts">
	import CopyText from '#lib/components/CopyText.svelte';
	import { embedLine } from '#lib/api.ts';
	import { kindName } from '#lib/note-kinds.ts';
	import { partOf } from '#lib/note-time.ts';
	import type { SpokenAnswer } from '#lib/note-time.ts';
	import { onMount } from 'svelte';
	import { whenText } from '#lib/when.ts';
	import { playInRow } from '#lib/queue.ts';
	import ReactionBar from '#lib/components/ReactionBar.svelte';
	import FavouriteButton from '#lib/components/FavouriteButton.svelte';
	import { LEGAL_WORDS, LICENCES } from '#lib/licences.ts';
	import { resolve } from '$app/paths';
	import { page } from '$app/state';
	import { goto } from '$app/navigation';
	import DOMPurify from 'dompurify';
	import { archive, annotations as annoApi, mediaRelation } from '#lib/api.ts';
	import type { MediaStore, Annotation, Tag } from '#lib/api.ts';
	import {
		allowedAnnotationTypes,
		canAdd,
		canChange,
		currentUser,
		dateLocale
	} from '#lib/stores.ts';
	import AnnotationViewer from '#lib/components/AnnotationViewer.svelte';
	import * as m from '#lib/i18n/messages.js';
	import { offerUndo } from '#lib/undo.ts';
	import MediaPlayer from '#lib/components/MediaPlayer.svelte';
	import type { ImageAnnotation } from '#lib/components/MediaPlayer.svelte';
	import UploadAnnotationModal from '#lib/components/UploadAnnotationModal.svelte';
	import ConvertAgain from '#lib/components/ConvertAgain.svelte';
	import ConsentPanel from '#lib/components/ConsentPanel.svelte';
	import CopyMediaModal from '#lib/components/CopyMediaModal.svelte';
	import HoldToAnswer from '#lib/components/HoldToAnswer.svelte';
	import ImportNoteButton from '#lib/components/ImportNoteButton.svelte';
	import SimilarRecordings from '#lib/components/SimilarRecordings.svelte';
	import WordsPanel from '#lib/components/WordsPanel.svelte';
	import Cover from '#lib/components/Cover.svelte';
	import Chapters from '#lib/components/Chapters.svelte';
	import ClipMaker from '#lib/components/ClipMaker.svelte';
	import PlacePanel from '#lib/components/PlacePanel.svelte';
	import FacePanel from '#lib/components/FacePanel.svelte';
	import SoundPanel from '#lib/components/SoundPanel.svelte';
	import FileProof from '#lib/components/FileProof.svelte';
	import SpotLayer from '#lib/components/SpotLayer.svelte';
	import SpotPanel from '#lib/components/SpotPanel.svelte';
	import type { Spot } from '#lib/spot.ts';
	import TakeBackAsk from '#lib/components/TakeBackAsk.svelte';
	import HardStory from '#lib/components/HardStory.svelte';
	import CoverPanel from '#lib/components/CoverPanel.svelte';
	import ExportButton from '#lib/components/ExportButton.svelte';
	import ShareLink from '#lib/components/ShareLink.svelte';
	import TagEditor from '#lib/components/TagEditor.svelte';
	import EditMediaModal from '#lib/components/EditMediaModal.svelte';

	const mediaUuid = $derived(page.params['slug'] ?? '');

	let recording = $state<MediaStore | null>(null);
	let annotations = $state<Annotation[]>([]);
	let loading = $state(true);
	let error = $state('');
	let showAnnotationModal = $state(false);
	let showEditModal = $state(false);
	let showDeleteConfirmation = $state(false);
	let showMenu = $state(false);

	// Edit modal fields (bound)
	let mediaName = $state('');
	let mediaDescription = $state('');
	let mediaIsPublic = $state(true);
	const answered = $derived(recording?.extra_group_response?.filter((a) => a.response) ?? []);
	let showCopyModal = $state(false);
	/** A picture or a document has no parts and no sound */
	const plays = $derived(/^(audio|video)\//.test(recording?.file_extension ?? ''));

	const seen = $derived(/^(image|video)\//.test(recording?.file_extension ?? ''));

	// ── Places in the picture ────────────────────────────────────────────────
	let pointing = $state(false);
	let drawn = $state<Spot | null>(null);
	let spotNote = $state('');

	/** In a video, go to the moment first: elsewhere the circle would lie on something else */
	function showSpot(uuid: string): void {
		spotNote = uuid;
		const part = partOf(annotations.find((a) => a.uuid === uuid)?.media_target ?? '');
		if (!part || !plays) return;
		mediaPlayerRef?.pause();
		mediaPlayerRef?.seek(part[0]);
	}
	function showNote(note: Annotation): void {
		showSpot(note.uuid);
		document
			.querySelector('.media-player-container')
			?.scrollIntoView({ behavior: 'smooth', block: 'center' });
	}

	/** The second that a shared link names */
	const startAt = Math.max(0, Number(page.url.searchParams.get('t')) || 0);

	let mediaPlayerRef = $state<{
		playSnippet: (start: number, end: number) => void;
		pause: () => void;
		resume: () => void;
		seek: (seconds: number) => void;
	} | null>(null);

	// Cross-media references (marginalia)
	let mediaRefs = $state<Annotation[]>([]);
	let annotationError = $state<string | null>(null);
	let annotationRetrying = $state(false);

	async function loadAnnotations(): Promise<void> {
		annotationError = null;
		annotationRetrying = false;
		try {
			const annoResp = await annoApi.byMedia(mediaUuid);
			annotations = annoResp.data;
		} catch {
			annotationError = m.notes_failed();
		}
	}

	function retryAnnotations(): void {
		annotationRetrying = true;
		void loadAnnotations().finally(() => {
			annotationRetrying = false;
		});
	}

	/** Image annotations whose annotation_image is set — passed to MediaPlayer for overlay. */
	const noteParts = $derived(
		annotations.flatMap((a): [number, number][] => {
			const part = partOf(a.media_target);
			return part ? [part] : [];
		})
	);
	const spokenAnswers = $derived(
		annotations.flatMap((a): SpokenAnswer[] =>
			a.annotation_audio
				? [
						{
							uuid: a.uuid,
							media_target: a.media_target,
							src: a.annotation_audio,
							author: a.created_by?.username ?? ''
						}
					]
				: []
		)
	);
	const imageAnnotations = $derived(
		annotations
			.filter(
				(a): a is Annotation & { annotation_image: string } =>
					a.annotation_type === 'image' && a.annotation_image !== null
			)
			.map((a): ImageAnnotation => ({
				media_target: a.media_target,
				annotation_image: a.annotation_image
			}))
	);

	onMount(async () => {
		try {
			const mediaResp = await archive.get(mediaUuid);
			recording = mediaResp.data;
		} catch {
			error = m.recording_failed();
		} finally {
			loading = false;
		}
		// Load annotations independently — don't block player render
		await loadAnnotations();
		// Load cross-media references
		try {
			const { data } = await mediaRelation.mediaRefs(mediaUuid);
			mediaRefs = data;
		} catch {
			// Silently fail — marginalia is supplementary
		}
	});

	function formatTime(seconds: number): string {
		const m = Math.floor(seconds / 60);
		const s = Math.floor(seconds % 60);
		return `${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`;
	}

	function handlePlaySnippet(start: number, end: number) {
		mediaPlayerRef?.playSnippet(start, end);
	}

	function handleAnnotationDeleted(id: number) {
		const note = annotations.find((a) => a.id === id);
		annotations = annotations.filter((a) => a.id !== id);
		if (!note) return;
		offerUndo(m.undo_note_deleted(), async () => {
			await annoApi.restore(note.uuid);
			await loadAnnotations();
		});
	}

	function handleAnnotationUpdated(updated: Annotation) {
		annotations = annotations.map((a) => (a.uuid === updated.uuid ? updated : a));
	}

	/** The page goes away, the sound stays */
	function keepPlaying(at: number): void {
		if (recording)
			playInRow([{ uuid: recording.uuid, name: recording.name, group: recording.group.id }], at);
	}

	function editMedia() {
		if (!recording) return;
		mediaName = recording.name;
		mediaDescription = recording.description;
		mediaIsPublic = recording.is_public;
		showMenu = false;
		showEditModal = true;
	}

	async function deleteMedia() {
		if (!recording) return;
		loading = true;
		try {
			const { uuid, name } = recording;
			const here = page.url.pathname;
			await archive.delete(uuid);
			await goto('..');
			offerUndo(m.undo_recording_deleted({ name }), async () => {
				await archive.restore(uuid);
				await goto(here);
			});
		} catch (err) {
			console.error('Error deleting media:', err);
			error = m.delete_failed();
		} finally {
			loading = false;
			showDeleteConfirmation = false;
		}
	}
</script>

{#snippet spots()}
	<SpotLayer notes={annotations} {pointing} bind:drawn bind:chosen={() => spotNote, showSpot} />
{/snippet}

{#if loading}
	<div class="flex h-screen items-center justify-center">
		<p class="font-body text-gray-500">{m.activity_loading()}</p>
	</div>
{:else if error}
	<div
		class="mx-4 mt-4 border border-red-300 bg-red-50 px-4 py-3 font-body text-sm text-red-700"
		role="alert"
	>
		<span>{error}</span>
	</div>
{:else if recording}
	<div class="mx-auto max-w-6xl px-4 py-6">
		<!-- Back + options -->
		<div class="mb-4 flex items-center justify-between">
			<button
				class="font-body text-sm text-gray-500 hover:underline"
				onclick={() => window.history.back()}
			>
				&larr; {m.back_button()}
			</button>
			{#if $currentUser}
				{const mayChange = $derived($canChange(recording.group.id, recording.created_by?.id))}
				<div class="relative">
					<button
						class="px-3 py-1 font-body text-sm text-gray-500 hover:bg-gray-100"
						onclick={() => (showMenu = !showMenu)}
						aria-label={m.recording_options()}
					>
						&hellip;
					</button>
					{#if showMenu}
						<div class="absolute right-0 top-8 z-10 border border-gray-200 bg-white shadow-sm">
							<button
								class="block w-full px-4 py-2 text-left font-body text-sm hover:bg-gray-50"
								onclick={() => {
									showCopyModal = true;
									showMenu = false;
								}}
							>
								{m.media_menu_copy()}
							</button>
							<ExportButton
								kind="archive"
								id={recording.uuid}
								class="block w-full px-4 py-2 text-left font-body text-sm hover:bg-gray-50"
							/>
							{#if $canAdd(recording.group.id)}<ImportNoteButton
									recordingUuid={recording.uuid}
								/>{/if}
							{#if mayChange}
								<button
									class="block w-full px-4 py-2 text-left font-body text-sm hover:bg-gray-50"
									onclick={editMedia}
								>
									{m.media_menu_edit()}
								</button>
								<button
									class="block w-full px-4 py-2 text-left font-body text-sm text-red-600 hover:bg-gray-50"
									onclick={() => {
										showDeleteConfirmation = true;
										showMenu = false;
									}}
								>
									{m.media_menu_delete()}
								</button>
							{/if}
						</div>
					{/if}
				</div>
			{/if}
		</div>

		<!-- Main layout: media + annotations side-by-side (newspaper editorial) -->
		<div class="grid grid-cols-1 gap-8 lg:grid-cols-12">
			<!-- Left column: player + metadata -->
			<div class="lg:col-span-7">
				{#if recording.conversion_failed && $canChange(recording.group.id, recording.created_by?.id)}
					<ConvertAgain uuid={recording.uuid} ondone={(ready: MediaStore) => (recording = ready)} />
				{/if}
				<HardStory warning={recording.warning}>
					{#if recording.file_extension.startsWith('audio/')}
						<Cover src={recording.cover} class="mb-3 max-h-80 w-full" />
					{/if}
					{#if recording.upload}
						<MediaPlayer
							bind:this={mediaPlayerRef}
							src={recording.upload}
							streamUrl={recording.stream_url}
							cleanUrl={recording.clean_sound ?? ''}
							{startAt}
							sound={recording.file_extension.startsWith('audio/')}
							controls={true}
							{imageAnnotations}
							{spokenAnswers}
							soundShape={recording.sound_shape}
							{noteParts}
							transcriptUrl={recording.transcript_vtt_url}
							resumeId={recording.uuid}
							onleave={keepPlaying}
							overlay={seen ? spots : undefined}
						/>
						{#if seen}
							<SpotPanel
								recordingUuid={recording.uuid}
								notes={annotations}
								mayAdd={$canAdd(recording.group.id)}
								timed={plays}
								bind:pointing
								bind:drawn
								bind:chosen={() => spotNote, showSpot}
								onpoint={() => mediaPlayerRef?.pause()}
								onadd={(note: Annotation) => (annotations = [...annotations, note])}
							/>
						{/if}
						{#if plays}<ReactionBar
								uuid={recording.uuid}
								onseek={(to: number) => mediaPlayerRef?.seek(to)}
							/>{/if}
						{#if plays}
							<Chapters
								{recording}
								canEdit={$canChange(recording.group.id, recording.created_by?.id)}
								onseek={(to: number) => mediaPlayerRef?.seek(to)}
								onchange={(changed: MediaStore) => (recording = changed)}
							/>
						{/if}
						{#if !pointing && $canAdd(recording.group.id) && $allowedAnnotationTypes.includes('audio')}
							<HoldToAnswer
								recordingUuid={recording.uuid}
								target={plays ? undefined : ''}
								onstart={() => mediaPlayerRef?.pause()}
								onend={() => mediaPlayerRef?.resume()}
								onanswer={(note: Annotation) => (annotations = [...annotations, note])}
							/>
						{/if}
					{:else}
						<div
							class="flex h-48 items-center justify-center bg-gray-100 font-body text-sm text-gray-500"
						>
							{m.recording_preparing()}
						</div>
					{/if}
				</HardStory>

				{#if plays}
					<WordsPanel
						uuid={recording.uuid}
						canEdit={$canChange(recording.group.id, recording.created_by?.id)}
						onseek={(to: number) => mediaPlayerRef?.seek(to)}
					/>
				{/if}

				<header class="mt-6 border-b border-gray-200 pb-4">
					<h1 class="font-heading text-3xl font-black tracking-tight">{recording.name}</h1>
					<p class="mt-1 font-body text-sm text-gray-500">
						{new Date(recording.created_at).toLocaleDateString($dateLocale, {
							day: 'numeric',
							month: 'short',
							year: 'numeric'
						})}
					</p>
					{#if $currentUser}<FavouriteButton uuid={recording.uuid} />{/if}
					{#if recording.speaker}
						<p class="mt-1 font-body">
							{m.speaker_is()}
							<a
								class="underline"
								href={resolve(
									`search?${new URLSearchParams({
										speaker: recording.speaker,
										in: String(recording.group.id)
									}).toString()}`
								)}
							>
								{recording.speaker}
							</a>
						</p>
					{/if}
					{#if recording.happened}
						<p class="mt-1 font-body">
							{m.when_was({ when: whenText(recording.happened, $dateLocale) })}
						</p>
					{/if}
					{#if recording.place}<p class="mt-1 font-body">
							{m.place_was({ place: recording.place })}
						</p>{/if}
					{#if typeof recording.map_x === 'number' && recording.group.map_picture}
						<p class="font-body">
							<a
								href={resolve(`groups/${recording.group.id}/map?at=${recording.uuid}`)}
								class="underline"
							>
								🗺 {m.place_on_map()}
							</a>
						</p>
					{/if}
					{#if recording.licence}
						<p class="mt-1 font-body text-sm">
							{m.licence_is()}
							{#if LEGAL_WORDS[recording.licence]}
								<a class="underline" rel="license" href={LEGAL_WORDS[recording.licence]}>
									{LICENCES[recording.licence]()}
								</a>
							{:else}{LICENCES[recording.licence]()}{/if}
						</p>
					{/if}
					{#if !recording.is_public}
						<p class="mt-2 inline-block bg-gray-900 px-2 py-1 font-body text-sm text-white">
							{m.media_private_badge()}
						</p>
						{#if recording.opens_on}
							<p class="mt-1 font-body text-sm">
								{m.opens_on_day({
									day: new Date(`${recording.opens_on}T00:00`).toLocaleDateString($dateLocale, {
										dateStyle: 'long'
									})
								})}
							</p>
						{/if}
					{/if}
					{#if recording.is_public && recording.group.is_public}
						<div class="mt-3">
							<ShareLink kind="media" uuid={recording.uuid} name={recording.name} />
						</div>
						<details class="large-hides mt-3 font-body">
							<summary class="cursor-pointer text-sm underline">{m.embed_title()}</summary>
							<p class="my-2 text-sm">{m.embed_note()}</p>
							<CopyText text={embedLine(recording.uuid, recording.name)} label={m.embed_title()} />
						</details>
					{/if}
					<TagEditor
						tags={recording.tags}
						canEdit={$canAdd(recording.group.id)}
						onadd={async (name: string) => {
							recording = (await archive.addTag(mediaUuid, name)).data;
						}}
						onremove={async (tag: Tag) => {
							recording = (await archive.removeTag(mediaUuid, tag.id)).data;
						}}
					/>
					{#if $canChange(recording.group.id, recording.created_by?.id)}
						<div class="large-hides">
							<PlacePanel {recording} onchange={(changed: MediaStore) => (recording = changed)} />

							<CoverPanel {recording} onchange={(changed: MediaStore) => (recording = changed)} />

							<ConsentPanel {recording} onchange={(changed: MediaStore) => (recording = changed)} />

							{#if /^(image|video)\//.test(recording.file_extension) && recording.upload}
								<FacePanel {recording} onchange={(changed: MediaStore) => (recording = changed)} />
							{/if}

							{#if plays}
								<SoundPanel {recording} onchange={(changed: MediaStore) => (recording = changed)} />
							{/if}
						</div>
					{/if}
				</header>
				<!-- eslint-disable-next-line svelte/no-at-html-tags -->
				<div class="mt-4 font-body leading-relaxed text-gray-700">
					{@html DOMPurify.sanitize(recording.description)}
				</div>
				{#if answered.length > 0}
					<h2 class="mt-6 font-heading text-lg font-bold">{m.media_details()}</h2>
					<dl class="mt-2 font-body">
						{#each answered as a (a.question_id)}
							<div class="border-t border-gray-200 py-2">
								<dt class="text-sm text-gray-600">{a.question}</dt>
								<dd class="break-words">{a.response}</dd>
							</div>
						{/each}
					</dl>
				{/if}

				{#if plays}
					<p class="my-4 font-body">
						<a class="underline" href={resolve(`compare?a=${recording.uuid}`)}>
							{m.compare_with()}
						</a>
					</p>
				{/if}

				<div class="large-hides">
					{#if plays}
						<ClipMaker {recording} />
					{/if}

					<FileProof uuid={recording.uuid} />
				</div>
				{#if !$canChange(recording.group.id, recording.created_by?.id)}<TakeBackAsk
						uuid={recording.uuid}
						kind="take_back"
					/><TakeBackAsk uuid={recording.uuid} kind="problem" />{/if}
				<SimilarRecordings uuid={recording.uuid} />
			</div>

			<!-- Right column: annotations as editorial marginalia -->
			<aside class="border-l border-gray-200 pl-6 lg:col-span-5">
				<div class="sticky top-20">
					<div class="mb-4 flex items-baseline justify-between border-b border-gray-900 pb-2">
						<h3 class="font-heading text-lg font-bold">{m.list_notes()}</h3>
						{#if $canAdd(recording.group.id)}
							<button
								class="border border-gray-900 px-3 py-1 font-body text-xs tracking-wide hover:bg-gray-900 hover:text-white"
								onclick={() => (showAnnotationModal = true)}
							>
								+ {m.note_new()}
							</button>
						{:else}
							<a href={resolve(`groups/${recording.group.id}`)} class="font-body text-sm underline">
								{m.media_join_to_add()}
							</a>
						{/if}
					</div>
					{#if annotationError}
						<div class="py-4 text-center">
							<p class="mb-2 font-body text-sm text-red-700">{annotationError}</p>
							<button
								class="font-body text-sm text-gray-600 underline-offset-2 hover:underline"
								disabled={annotationRetrying}
								onclick={retryAnnotations}
							>
								{annotationRetrying ? m.activity_loading() : m.activity_again()}
							</button>
						</div>
					{:else}
						<AnnotationViewer
							{annotations}
							onPlaySnippet={handlePlaySnippet}
							{formatTime}
							onAnnotationDeleted={handleAnnotationDeleted}
							onAnnotationUpdated={handleAnnotationUpdated}
							onSpeakStart={() => mediaPlayerRef?.pause()}
							onSpeakEnd={() => mediaPlayerRef?.resume()}
							onShowSpot={seen ? showNote : undefined}
						/>
					{/if}
				</div>
			</aside>
		</div>

		<!-- Cross-media references ("See also" marginalia) — below on mobile, sidebar on desktop -->
		{#if mediaRefs.length > 0}
			<section class="mt-10 border-t border-gray-200 pt-6 lg:mt-8">
				<h3 class="mb-3 font-heading text-lg font-bold">{m.recording_linked_from()}</h3>
				<div class="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
					{#each mediaRefs as ref}
						<a
							href={resolve(
								`groups/${ref.group ?? recording.group.id}/media/${ref.media_reference_id}`
							)}
							class="block border-l-2 border-gray-200 py-2 pl-3 hover:bg-gray-50"
						>
							<p class="line-clamp-2 font-body text-sm text-gray-700">
								{ref.annotation_text || 'Media reference'}
							</p>
							<span class="font-body text-xs text-gray-400">
								{kindName(ref.annotation_type)} · {new Date(ref.created_at).toLocaleDateString(
									$dateLocale,
									{ dateStyle: 'medium' }
								)}
							</span>
						</a>
					{/each}
				</div>
			</section>
		{/if}
	</div>

	{#if showAnnotationModal}
		<UploadAnnotationModal bind:showAnnotationModal {recording} bind:annotations />
	{/if}

	{#if showEditModal}
		<EditMediaModal
			bind:showEditModal
			bind:mediaName
			bind:mediaDescription
			care={recording}
			groupId={recording.group.id}
			bind:isPublic={mediaIsPublic}
			collectionIsPublic={recording.group.is_public}
			questions={recording.group.extra_group_questions}
			givenAnswers={recording.extra_group_response ?? []}
			recordingUuid={recording.uuid}
			onSaved={(saved: MediaStore) => (recording = saved)}
		/>
	{/if}

	{#if showCopyModal}
		<CopyMediaModal {recording} onclose={() => (showCopyModal = false)} />
	{/if}

	{#if showDeleteConfirmation}
		<div class="fixed inset-0 z-50 flex items-center justify-center bg-black/50">
			<div class="border border-gray-200 bg-white p-6 shadow-lg">
				<h2 class="font-heading text-lg font-bold">{m.delete_title()}</h2>
				<p class="mt-2 font-body text-sm text-gray-700">{m.delete_note()}</p>
				<div class="mt-4 flex justify-end gap-3">
					<button
						class="border border-gray-300 px-4 py-2 font-body text-sm hover:bg-gray-100"
						onclick={() => (showDeleteConfirmation = false)}
					>
						{m.members_cancel()}
					</button>

					<button
						class="border border-red-500 px-4 py-2 font-body text-sm text-red-600 hover:bg-red-50"
						onclick={() => void deleteMedia()}
					>
						{m.delete_confirm()}
					</button>
				</div>
			</div>
		</div>
	{/if}
{/if}
