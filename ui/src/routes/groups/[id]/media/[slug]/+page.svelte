<script lang="ts">
	import { partIn, partsOfRecording } from '#lib/parts.ts';
	import Parts from '#lib/components/Parts.svelte';
	import RecordingArt from '#lib/components/RecordingArt.svelte';
	import CopyText from '#lib/components/CopyText.svelte';
	import { embedLine } from '#lib/api.ts';
	import { kindName } from '#lib/note-kinds.ts';
	import { partOf, targetText, partsOfPerson } from '#lib/note-time.ts';
	import type { OtherVoice, SpokenAnswer, TimePart } from '#lib/note-time.ts';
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
		dateLocale,
		playbackPosition
	} from '#lib/stores.ts';
	import AnnotationViewer from '#lib/components/AnnotationViewer.svelte';
	import * as m from '#lib/i18n/messages.js';
	import { offerUndo } from '#lib/undo.ts';
	import MediaPlayer from '#lib/components/MediaPlayer.svelte';
	import type { ImageAnnotation } from '#lib/components/MediaPlayer.svelte';
	import NoteWriter from '#lib/components/NoteWriter.svelte';
	import ConvertAgain from '#lib/components/ConvertAgain.svelte';
	import ConsentPanel from '#lib/components/ConsentPanel.svelte';
	import CopyMediaModal from '#lib/components/CopyMediaModal.svelte';
	import HoldToAnswer from '#lib/components/HoldToAnswer.svelte';
	import ImportNoteButton from '#lib/components/ImportNoteButton.svelte';
	import SimilarRecordings from '#lib/components/SimilarRecordings.svelte';
	import WordsPanel from '#lib/components/WordsPanel.svelte';
	import Cover from '#lib/components/Cover.svelte';
	import Chapters from '#lib/components/Chapters.svelte';
	import CitePanel from '#lib/components/CitePanel.svelte';
	import AddToList from '#lib/components/AddToList.svelte';
	import PeopleSpeaking from '#lib/components/PeopleSpeaking.svelte';
	import SayAgain from '#lib/components/SayAgain.svelte';
	import WhoSpeaks from '#lib/components/WhoSpeaks.svelte';
	import ThingsOfRecording from '#lib/components/ThingsOfRecording.svelte';
	import ToDoList from '#lib/components/ToDoList.svelte';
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
	/** The part that the next note is about, when the person drew one */
	let marked = $state.raw<TimePart | null>(null);
	const mayAdd = $derived(recording !== null && $canAdd(recording.group.id));
	const addNote = (note: Annotation): void => {
		annotations = [...annotations, note];
		marked = null;
	};
	let showEditModal = $state(false);
	let showDeleteConfirmation = $state(false);

	// Edit modal fields (bound)
	let mediaName = $state('');
	let mediaDescription = $state('');
	let mediaIsPublic = $state(true);
	const answered = $derived(recording?.extra_group_response?.filter((a) => a.response) ?? []);
	let showCopyModal = $state(false);
	/** A picture or a document has no parts and no sound */
	const plays = $derived(/^(audio|video)\//.test(recording?.file_extension ?? ''));

	const parts = $derived(partsOfRecording({ plays }));
	const wanted = $derived(page.url.searchParams.get('part'));
	// The tools are not a part: a listener does not need them
	const more = $derived(wanted === 'more');
	const part = $derived(more ? 'more' : partIn(parts, wanted));
	const here = $derived(resolve(`groups/${page.params['id'] ?? ''}/media/${mediaUuid}`));
	const mayChange = $derived(
		recording !== null && $canChange(recording.group.id, recording.created_by?.id)
	);
	const open = $derived(recording !== null && recording.is_public && recording.group.is_public);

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
		play: () => void;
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
			const part = a.said_again ? null : partOf(a.media_target);
			return part ? [part] : [];
		})
	);
	const spokenAnswers = $derived(
		annotations.flatMap((a): SpokenAnswer[] =>
			a.annotation_audio && !a.said_again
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
	const otherVoices = $derived(
		annotations.flatMap((a): OtherVoice[] =>
			a.annotation_audio && a.said_again
				? [
						{
							uuid: a.uuid,
							media_target: a.media_target,
							src: a.annotation_audio,
							author: a.created_by?.username ?? '',
							language: a.said_again === 'slow' ? '' : (a.said_in ?? '')
						}
					]
				: []
		)
	);
	/** Hear only this person */
	let onlyPerson = $state('');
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

	async function loadRecording(): Promise<void> {
		try {
			recording = (await archive.get(mediaUuid)).data;
		} catch {
			error = m.recording_failed();
		} finally {
			loading = false;
		}
	}

	async function loadMediaRefs(): Promise<void> {
		try {
			mediaRefs = (await mediaRelation.mediaRefs(mediaUuid)).data;
		} catch {
			// Silently fail — marginalia is supplementary
		}
	}

	// None needs the answer of another
	onMount(() => {
		void loadRecording();
		void loadAnnotations();
		void loadMediaRefs();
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
		if (!recording) return;
		const { uuid, name, group, upload, stream_url } = recording;
		playInRow([{ uuid, name, group: group.id, file: { upload, stream_url } }], at);
	}

	function editMedia() {
		if (!recording) return;
		mediaName = recording.name;
		mediaDescription = recording.description;
		mediaIsPublic = recording.is_public;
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

{#snippet noteList(shown: Annotation[])}
	<AnnotationViewer
		annotations={shown}
		onPlaySnippet={handlePlaySnippet}
		{formatTime}
		onAnnotationDeleted={handleAnnotationDeleted}
		onAnnotationUpdated={handleAnnotationUpdated}
		onSpeakStart={() => mediaPlayerRef?.pause()}
		onSpeakEnd={() => mediaPlayerRef?.resume()}
		onShowSpot={seen ? showNote : undefined}
	/>
{/snippet}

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
	<div class="mx-auto max-w-3xl px-4 py-4 font-body">
		<button class="mb-2 py-2 text-gray-600 hover:underline" onclick={() => window.history.back()}>
			&larr; {m.back_button()}
		</button>
		{#if recording.conversion_failed && mayChange}
			<ConvertAgain uuid={recording.uuid} ondone={(ready: MediaStore) => (recording = ready)} />
		{/if}
		<div class="mb-4 flex items-center gap-4">
			<RecordingArt {recording} class="h-20 w-20 shrink-0 overflow-hidden rounded-card" />
			<div class="min-w-0">
				<h1 class="break-words text-2xl font-bold">{recording.name}</h1>
				<p class="text-gray-600">
					{recording.speaker ? `${recording.speaker} · ` : ''}<a
						href={resolve(`groups/${recording.group.id}`)}
						class="underline"
					>
						{recording.group.name}
					</a>
				</p>
			</div>
		</div>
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
					{otherVoices}
					only={onlyPerson ? partsOfPerson(recording.turns ?? [], onlyPerson) : []}
					soundShape={recording.sound_shape}
					{noteParts}
					{marked}
					onmark={mayAdd ? (part: TimePart) => (marked = part) : undefined}
					transcriptUrl={recording.transcript_vtt_url}
					resumeId={recording.uuid}
					onleave={keepPlaying}
					overlay={seen ? spots : undefined}
				/>
				{#if seen}
					<SpotPanel
						recordingUuid={recording.uuid}
						notes={annotations}
						{mayAdd}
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
				{#if plays && recording.turns?.length}<PeopleSpeaking
						turns={recording.turns}
						bind:only={onlyPerson}
					/>{/if}
				{#if plays && !more}
					<Chapters
						{recording}
						canEdit={false}
						onseek={(to: number) => mediaPlayerRef?.seek(to)}
						onchange={(changed: MediaStore) => (recording = changed)}
					/>
				{/if}
				{#if !pointing && mayAdd && $allowedAnnotationTypes.includes('audio')}
					<HoldToAnswer
						recordingUuid={recording.uuid}
						target={plays ? (marked ? targetText(marked) : undefined) : ''}
						onstart={() => mediaPlayerRef?.pause()}
						onend={() => mediaPlayerRef?.resume()}
						onanswer={addNote}
					/>
				{/if}
				{#if !pointing && mayAdd}
					<NoteWriter
						{recording}
						bind:part={marked}
						onadd={addNote}
						onstart={() => mediaPlayerRef?.pause()}
						onhear={([from, to]: TimePart) => mediaPlayerRef?.playSnippet(from, to)}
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

		<div
			class="mt-4 flex flex-wrap items-center justify-center gap-3"
			data-sveltekit-replacestate
			data-sveltekit-noscroll
		>
			{#if $currentUser}<FavouriteButton uuid={recording.uuid} />{/if}
			{#if open}<ShareLink kind="media" uuid={recording.uuid} name={recording.name} />{/if}
			<a
				href={more ? here : `${here}?part=more`}
				class={['btn large-hides', more && 'font-bold']}
				aria-expanded={more}
			>
				{m.part_more()}
			</a>
		</div>

		{#if more}
			<section class="mt-6" aria-label={m.part_more()}>
				<div class="flex flex-wrap gap-3">
					{#if mayChange}<button class="btn" onclick={editMedia}>{m.media_menu_edit()}</button>{/if}
					{#if $currentUser}
						<button class="btn" onclick={() => (showCopyModal = true)}>
							{m.media_menu_copy()}
						</button>
						<ExportButton kind="archive" id={recording.uuid} class="btn" />
					{/if}
					{#if mayAdd}<ImportNoteButton recordingUuid={recording.uuid} />{/if}
					{#if mayChange}
						<button class="btn text-red-700" onclick={() => (showDeleteConfirmation = true)}>
							{m.media_menu_delete()}
						</button>
					{/if}
				</div>
				{#if mayChange || (mayAdd && plays)}
					<h2 class="mb-2 mt-6 text-lg">{m.more_work()}</h2>
					<div class="tools">
						{#if mayChange}
							{#if plays}
								<WhoSpeaks {recording} onchange={(changed: MediaStore) => (recording = changed)} />
							{/if}
							{#if plays}
								<Chapters
									{recording}
									canEdit
									onseek={(to: number) => mediaPlayerRef?.seek(to)}
									onchange={(changed: MediaStore) => (recording = changed)}
								/>
							{/if}
						{/if}
						{#if plays && mayAdd && $allowedAnnotationTypes.includes('audio')}
							<SayAgain
								{recording}
								notes={annotations}
								onadd={addNote}
								onlisten={(from: number) => {
									mediaPlayerRef?.seek(from);
									mediaPlayerRef?.play();
								}}
								onstop={() => mediaPlayerRef?.pause()}
								onhear={([from, to]: TimePart) => mediaPlayerRef?.playSnippet(from, to)}
							/>
						{/if}
						{#if plays && mayAdd}
							<details>
								<summary>{m.todo_here()}</summary>
								<ToDoList
									groupId={recording.group.id}
									{mayAdd}
									recording={recording.uuid}
									now={() => $playbackPosition}
								/>
							</details>
						{/if}
						{#if mayChange}
							<PlacePanel {recording} onchange={(changed: MediaStore) => (recording = changed)} />
							<CoverPanel {recording} onchange={(changed: MediaStore) => (recording = changed)} />
						{/if}
					</div>
				{/if}
				{#if plays || open || $currentUser !== null}
					<h2 class="mb-2 mt-6 text-lg">{m.more_share()}</h2>
					<div class="tools">
						{#if $currentUser}<AddToList recordings={[recording.uuid]} />{/if}
						{#if plays}<ClipMaker {recording} />{/if}
						{#if open}<CitePanel {recording} />{/if}
						{#if recording.is_public && recording.group.is_public}
							<details class="mt-3 font-body">
								<summary class="cursor-pointer text-sm underline">{m.embed_title()}</summary>
								<p class="my-2 text-sm">{m.embed_note()}</p>
								<CopyText
									text={embedLine(recording.uuid, recording.name)}
									label={m.embed_title()}
								/>
							</details>
						{/if}
					</div>
				{/if}
				<h2 class="mb-2 mt-6 text-lg">{m.more_care()}</h2>
				<div class="tools">
					{#if mayChange}
						<ConsentPanel {recording} onchange={(changed: MediaStore) => (recording = changed)} />
						<p><a href={`${here}/receipt`}>{m.receipt_title()}</a></p>
						{#if /^(image|video)\//.test(recording.file_extension) && recording.upload}
							<FacePanel {recording} onchange={(changed: MediaStore) => (recording = changed)} />
						{/if}
						{#if plays}
							<SoundPanel {recording} onchange={(changed: MediaStore) => (recording = changed)} />
						{/if}
					{/if}
					<FileProof uuid={recording.uuid} />
					{#if !mayChange}
						<TakeBackAsk uuid={recording.uuid} kind="take_back" />
						<TakeBackAsk uuid={recording.uuid} kind="problem" />
					{/if}
				</div>
			</section>
		{/if}

		<div class="mt-4 font-body leading-relaxed text-gray-700">
			{@html DOMPurify.sanitize(recording.description)}
		</div>

		<Parts {parts} chosen={part} address={here} />

		{#if part === 'words'}
			<WordsPanel
				uuid={recording.uuid}
				canEdit={mayChange}
				onseek={(to: number) => mediaPlayerRef?.seek(to)}
			/>
			<p class="my-4 font-body">
				<a class="underline" href={resolve(`compare?a=${recording.uuid}`)}>
					{m.compare_with()}
				</a>
			</p>
		{:else if part === 'about'}
			<section>
				<p class="mt-1 font-body text-sm text-gray-500">
					{new Date(recording.created_at).toLocaleDateString($dateLocale, {
						day: 'numeric',
						month: 'short',
						year: 'numeric'
					})}
				</p>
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
				{#if recording.language}
					<p class="mt-1 font-body">
						{m.language_is()}
						<a
							class="underline"
							href={resolve(
								`search?${new URLSearchParams({ language: recording.language }).toString()}`
							)}
						>
							{recording.language}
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
				<TagEditor
					tags={recording.tags}
					canEdit={mayAdd}
					onadd={async (name: string) => {
						recording = (await archive.addTag(mediaUuid, name)).data;
					}}
					onremove={async (tag: Tag) => {
						recording = (await archive.removeTag(mediaUuid, tag.id)).data;
					}}
				/>
				{#if answered.length > 0}
					<h2 class="mt-6 font-heading text-lg font-bold">{m.media_details()}</h2>
					<dl class="mt-2 font-body">
						{#each answered as a (a.question_id)}
							<div class="border-t border-line py-2">
								<dt class="text-sm text-gray-600">{a.question}</dt>
								<dd class="break-words">{a.response}</dd>
							</div>
						{/each}
					</dl>
				{/if}
				<ThingsOfRecording uuid={recording.uuid} />
				<SimilarRecordings uuid={recording.uuid} />
			</section>
			{#if mediaRefs.length > 0}
				<section class="mt-10 border-t border-line pt-6 lg:mt-8">
					<h3 class="mb-3 font-heading text-lg font-bold">{m.recording_linked_from()}</h3>
					<div class="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
						{#each mediaRefs as ref}
							<a
								href={resolve(
									`groups/${ref.group ?? recording.group.id}/media/${ref.media_reference_id}`
								)}
								class="block border-l-2 border-line py-2 pl-3 hover:bg-gray-50"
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
		{:else if part === 'notes'}
			<section aria-label={m.list_notes()}>
				{#if !mayAdd}<p class="mb-4">
						<a href={resolve(`groups/${recording.group.id}`)} class="underline">
							{m.media_join_to_add()}
						</a>
					</p>{/if}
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
					<!-- Both lists get every reply: each stands only under its own note -->
					{@render noteList(annotations.filter((a) => a.reply_to !== null || !a.said_again))}
					{#if otherVoices.length}
						<details class="mt-4">
							<summary class="cursor-pointer py-3 text-lg">
								{m.again_voices({ count: String(otherVoices.length) })}
							</summary>
							{@render noteList(annotations.filter((a) => a.reply_to !== null || a.said_again))}
						</details>
					{/if}
				{/if}
			</section>
		{/if}
	</div>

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
			<div class="border border-line bg-white p-6 shadow-lg">
				<h2 class="font-heading text-lg font-bold">{m.delete_title()}</h2>
				<p class="mt-2 font-body text-sm text-gray-700">{m.delete_note()}</p>
				<div class="mt-4 flex justify-end gap-3">
					<button
						class="border border-line px-4 py-2 font-body text-sm hover:bg-gray-100"
						onclick={() => (showDeleteConfirmation = false)}
					>
						{m.members_cancel()}
					</button>

					<button class="btn btn-warn" onclick={() => void deleteMedia()}>
						{m.delete_confirm()}
					</button>
				</div>
			</div>
		</div>
	{/if}
{/if}
