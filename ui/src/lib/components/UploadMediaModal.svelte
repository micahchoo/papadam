<script lang="ts">
	import { onDestroy } from 'svelte';
	import { pollJob } from '#lib/events.ts';
	import type { JobPoller } from '#lib/events.ts';
	import ManyUploads from '#lib/components/ManyUploads.svelte';
	import WhenField from '#lib/components/WhenField.svelte';
	import SpeakerField from '#lib/components/SpeakerField.svelte';
	import TrimChoice from '#lib/components/TrimChoice.svelte';
	import type { Part } from '#lib/cut.ts';
	import Recorder from '#lib/components/Recorder.svelte';
	import CustomQuestionsFields from '#lib/components/CustomQuestionsFields.svelte';
	import { findProblems, startAnswers, toFormField } from '#lib/custom-questions.ts';
	import type { Answers, Problem } from '#lib/custom-questions.ts';
	import * as m from '#lib/i18n/messages.js';
	import { canRecord } from '#lib/recorder.ts';
	import { dateLocale, selectedGroupDetails, groupMediaList } from '#lib/stores.ts';
	import AddFromLink from '#lib/components/AddFromLink.svelte';
	import type { MediaStore } from '#lib/api.ts';
	import { changePaper } from '#lib/paper.ts';
	import { isRecording } from '#lib/many-files.ts';
	import { sendRecording } from '#lib/send-recording.ts';
	import type { Progress } from '#lib/upload-parts.ts';
	import { WaitsInOutbox } from '#lib/outbox.ts';

	interface Props {
		showUploadModal: boolean;
	}
	let { showUploadModal = $bindable() }: Props = $props();

	let mediaName = $state('');
	let mediaDescription = $state('');
	let speaker = $state('');
	let happened = $state('');
	let tags = $state('');
	let previewUrl = $state('');
	let mediaFile = $state<File | null>(null);
	let preview = $state<HTMLVideoElement | null>(null);
	let part = $state<Part>({ start: null, end: null });
	let uploadState = $state<'idle' | 'uploading' | 'processing' | 'done' | 'error'>('idle');
	let processingStatus = $state('');
	let activePoller: JobPoller | null = null;
	/** Only for a file that is sent in parts */
	let progress = $state<Progress | null>(null);
	let stopper: AbortController | null = null;

	/** An iPhone may not give a whole folder; there one chooses many files */
	const canChooseFolder = 'webkitdirectory' in HTMLInputElement.prototype;
	const selectedGroupId = $derived($selectedGroupDetails?.id ?? null);
	const questions = $derived($selectedGroupDetails?.extra_group_questions ?? []);
	let answers = $state<Answers>(startAnswers($selectedGroupDetails?.extra_group_questions ?? []));
	let problems = $state<Record<number, Problem>>({});
	let missing = $state(false);
	/** More than one file: each gets the name of its file */
	let many = $state.raw<File[]>([]);
	let leftOut = $state(0);
	let sendingMany = $state(false);

	// Auto-close a beat after processing completes
	$effect(() => {
		if (uploadState === 'done') {
			setTimeout(() => closeUploadModal(), 1_200);
		}
	});

	onDestroy(() => {
		stopper?.abort();
		activePoller?.stop();
	});

	function closeUploadModal() {
		activePoller?.stop();
		activePoller = null;
		showUploadModal = false;
		mediaFile = null;
		many = [];
		sendingMany = false;
		mediaName = '';
		mediaDescription = '';
		speaker = '';
		happened = '';
		tags = '';
		if (previewUrl) URL.revokeObjectURL(previewUrl);
		previewUrl = '';
		uploadState = 'idle';
		processingStatus = '';
	}

	// ── A photo of paper ──────────────────────────────────────────────────────
	let original: File | null = null;
	let quarters = $state(0);
	let clearer = $state(false);
	let paperFailed = $state(false);

	/** Always from the original, so that nothing is lost by trying */
	async function changePicture(turn: number, clear: boolean): Promise<void> {
		if (!original) return;
		const from = original;
		quarters = turn % 4;
		clearer = clear;
		const changed = quarters === 0 && !clear ? from : await changePaper(from, quarters, clear);
		paperFailed = changed === null;
		if (from !== original) return;
		show(changed ?? from);
	}

	function setFile(file: File) {
		original = file;
		quarters = 0;
		clearer = false;
		paperFailed = false;
		show(file);
	}

	function show(file: File) {
		if (previewUrl) URL.revokeObjectURL(previewUrl);
		previewUrl = URL.createObjectURL(file);
		part = { start: null, end: null };
		mediaFile = file;
	}

	function forgetFile() {
		if (previewUrl) URL.revokeObjectURL(previewUrl);
		previewUrl = '';
		mediaFile = null;
	}

	function handleFileChange(event: Event) {
		const chosen = [...((event.target as HTMLInputElement).files ?? [])];
		const [first] = chosen;
		if (!first) return;
		if (chosen.length === 1) {
			many = [];
			leftOut = 0;
			setFile(first);
			return;
		}
		const recordings = chosen
			.filter(isRecording)
			.sort((a, b) => a.name.localeCompare(b.name, undefined, { numeric: true }));
		leftOut = chosen.length - recordings.length;
		many = recordings.length > 1 ? recordings : [];
		if (recordings.length === 1 && recordings[0]) setFile(recordings[0]);
		else forgetFile();
	}

	function handleRecorded(file: File) {
		setFile(file);
		// A person who speaks instead of typing can send at once
		mediaName ||= m.record_name({
			date: new Date().toLocaleString($dateLocale, { dateStyle: 'medium', timeStyle: 'short' })
		});
	}

	/** What one recording and many have in common */
	function commonForm(): FormData {
		const form = new FormData();
		form.append('group', String(selectedGroupId));
		form.append('speaker', speaker);
		form.append('happened', happened);
		form.append('tags', tags);
		if (questions.length > 0) form.append('extra_group_response', toFormField(answers));
		return form;
	}

	async function submitMedia() {
		problems = findProblems(questions, answers);
		missing = many.length === 0 && (!mediaFile || !mediaName.trim());
		if (!selectedGroupId || missing || Object.keys(problems).length > 0) return;
		if (many.length > 0) {
			sendingMany = true;
			return;
		}
		if (!mediaFile) return;
		const formData = commonForm();
		formData.append('name', mediaName);
		formData.append('description', mediaDescription);
		if (part.start !== null) formData.append('cut_start', String(part.start));
		if (part.end !== null) formData.append('cut_end', String(part.end));

		uploadState = 'uploading';
		progress = null;
		try {
			stopper = new AbortController();
			const newMedia = await sendRecording(
				mediaFile,
				formData,
				stopper.signal,
				(p) => (progress = p)
			);
			groupMediaList.update((list) => [...list, newMedia]);

			if (newMedia.job_id) {
				uploadState = 'processing';
				processingStatus = m.upload_waiting();
				activePoller = pollJob(newMedia.job_id, (status) => {
					if (status === 'complete') {
						processingStatus = m.upload_done();
						uploadState = 'done';
					} else if (status === 'failed' || status === 'not_found') {
						processingStatus = m.upload_convert_failed();
						uploadState = 'error';
					} else {
						processingStatus =
							status === 'in_progress' ? m.upload_converting() : m.upload_waiting();
					}
				});
			} else {
				// No conversion needed (e.g. unknown media type) — close immediately
				closeUploadModal();
			}
		} catch (err) {
			// It is safe there, and the bar at the top shows it
			if (err instanceof WaitsInOutbox) return closeUploadModal();
			if (stopper?.signal.aborted) return;
			console.error('Error uploading media:', err);
			uploadState = 'error';
			processingStatus = m.upload_failed();
		}
	}
</script>

<div class="fixed inset-0 z-50 flex items-center justify-center bg-gray-800 bg-opacity-50">
	<div class="max-h-screen w-full max-w-4xl overflow-y-auto rounded-lg bg-white p-6 shadow-lg">
		<h2 class="mb-6 text-center text-2xl font-bold text-gray-700">
			{m.upload_to({ name: $selectedGroupDetails?.name ?? '' })}
		</h2>

		{#if sendingMany && selectedGroupId}
			<ManyUploads
				files={many}
				groupId={selectedGroupId}
				form={commonForm}
				onclose={closeUploadModal}
			/>
		{:else if uploadState === 'uploading' || uploadState === 'processing' || uploadState === 'done'}
			<div class="flex flex-col items-center gap-4 py-10">
				{#if uploadState === 'uploading'}
					{#if progress}
						<progress
							max="1"
							value={progress.share}
							aria-label={m.upload_sending()}
							class="h-3 w-full max-w-sm"
						></progress>
						<p role="status" class="text-lg">
							{progress.wifi
								? m.outbox_wifi()
								: progress.waiting
									? m.upload_waiting_network()
									: m.upload_share({ percent: String(Math.floor(progress.share * 100)) })}
						</p>
						<p class="max-w-sm text-center text-sm text-gray-600">{m.upload_go_on_note()}</p>
						<button class="border border-gray-900 px-6 py-3" onclick={closeUploadModal}>
							{m.upload_stop()}
						</button>
					{:else}
						<p class="text-gray-600">{m.upload_sending()}</p>
					{/if}
				{:else if uploadState === 'done'}
					<p class="font-semibold text-green-600">{processingStatus}</p>
				{:else}
					<p class="text-blue-600">{processingStatus}</p>
					<div
						class="loader h-10 w-10 rounded-full border-4 border-t-4 border-gray-200 ease-linear"
					></div>
				{/if}
			</div>
		{:else}
			<div class="grid grid-cols-1 gap-8 md:grid-cols-2">
				<div>
					{#if !many.length}
						<label class="mb-2 block text-sm font-medium text-gray-600" for="upload-name">
							{m.upload_name()}
						</label>
						<input
							id="upload-name"
							type="text"
							bind:value={mediaName}
							class="mb-4 w-full rounded border border-gray-300 px-4 py-2 focus:outline-none focus:ring focus:ring-blue-200"
						/>
					{/if}
					{#if selectedGroupId}<SpeakerField bind:value={speaker} groupId={selectedGroupId} />{/if}
					<WhenField bind:value={happened} />
					{#if !many.length}
						<label class="mb-2 block text-sm font-medium text-gray-600" for="upload-desc">
							{m.upload_description()}
						</label>
						<textarea
							id="upload-desc"
							bind:value={mediaDescription}
							class="mb-4 h-28 w-full rounded border border-gray-300 px-4 py-2 focus:outline-none focus:ring focus:ring-blue-200"
						></textarea>
					{/if}
					<label class="mb-2 block text-sm font-medium text-gray-600" for="upload-tags">
						{m.upload_tags()}
					</label>
					<input
						id="upload-tags"
						type="text"
						bind:value={tags}
						placeholder={m.upload_tags_example()}
						class="mb-4 w-full rounded border border-gray-300 px-4 py-2 focus:outline-none focus:ring focus:ring-blue-200"
					/>
					<CustomQuestionsFields {questions} bind:answers {problems} />
					{#if missing}<p role="alert" class="text-sm text-red-700">{m.upload_missing()}</p>{/if}
					{#if uploadState === 'error'}
						<p role="alert" class="text-sm text-red-700">{processingStatus}</p>
					{/if}
				</div>
				<!-- The file comes first on a phone, where only one column fits -->
				<div class="order-first flex flex-col items-center md:order-none">
					<Recorder onrecorded={handleRecorded} />
					<label class="mb-2 block text-sm font-medium text-gray-600" for="upload-file">
						{canRecord() ? m.record_or_file() : m.upload_file()}
					</label>
					<input
						id="upload-file"
						type="file"
						multiple
						onchange={handleFileChange}
						class="mb-4 w-full rounded border border-gray-300 px-3 py-2 focus:outline-none"
					/>
					<label
						class="mb-4 w-full cursor-pointer border border-gray-400 px-3 py-3 text-center text-sm focus-within:ring-2 hover:bg-gray-100"
					>
						{m.paper_take()}
						<input
							type="file"
							accept="image/*"
							capture="environment"
							class="sr-only"
							onchange={handleFileChange}
						/>
					</label>
					{#if canChooseFolder}
						<label
							class="mb-4 w-full cursor-pointer border border-gray-400 px-3 py-3 text-center text-sm focus-within:ring-2 hover:bg-gray-100"
						>
							{m.many_choose()}
							<input type="file" webkitdirectory class="sr-only" onchange={handleFileChange} />
						</label>
					{/if}
					{#if selectedGroupId && !mediaFile && !many.length}
						<AddFromLink
							groupId={selectedGroupId}
							name={mediaName}
							onadded={(made: MediaStore) => {
								groupMediaList.update((list) => [...list, made]);
								closeUploadModal();
							}}
						/>
					{/if}
					{#if leftOut && !many.length && !mediaFile}<p role="alert" class="text-red-700">
							{m.many_none()}
						</p>
					{:else if leftOut}<p class="text-sm text-gray-700">
							{m.many_left_out({ count: String(leftOut) })}
						</p>{/if}
					{#if many.length}
						<p role="status" class="mt-2 self-start text-lg font-bold">
							{m.many_chosen({ count: String(many.length) })}
						</p>
						<p class="self-start text-sm text-gray-700">{m.many_note()}</p>
						<ul class="mt-2 max-h-48 w-full overflow-y-auto border-y border-gray-300 text-sm">
							{#each many as file}<li class="break-words py-1">{file.name}</li>{/each}
						</ul>
					{:else if previewUrl}
						{#if mediaFile?.type.startsWith('image/')}
							<img
								src={previewUrl}
								alt={m.note_kind_image()}
								class="mt-4 max-h-96 max-w-full border border-gray-300"
							/>
							<div class="mt-2 flex flex-wrap items-center gap-4">
								<button
									type="button"
									class="border border-gray-900 px-4 py-2"
									onclick={() => void changePicture(quarters + 1, clearer)}
								>
									↻ {m.paper_turn()}
								</button>
								<label class="flex items-center gap-2 py-2">
									<input
										type="checkbox"
										class="h-5 w-5"
										checked={clearer}
										onchange={(e: Event) =>
											void changePicture(quarters, (e.currentTarget as HTMLInputElement).checked)}
									/>
									{m.paper_clear()}
								</label>
							</div>
							{#if paperFailed}<p role="alert" class="text-sm text-red-700">
									{m.paper_failed()}
								</p>{/if}
						{:else}
							<div class="mt-4">
								<video
									bind:this={preview}
									controls
									src={previewUrl}
									class="w-full rounded-md shadow-md"
								>
									<track kind="captions" src="" label={m.upload_captions()} />
								</video>
							</div>
						{/if}
						{#if /^(audio|video)\//.test(mediaFile?.type ?? '')}<TrimChoice
								player={preview}
								bind:part
							/>{/if}
					{:else}
						<div
							class="mt-4 flex h-48 w-full items-center justify-center rounded-md bg-gray-100 text-gray-400"
						>
							{m.upload_no_preview()}
						</div>
					{/if}
				</div>
			</div>
			<div class="mt-6 flex justify-between">
				<button
					class="rounded bg-gray-500 px-4 py-2 text-white hover:bg-gray-600"
					onclick={closeUploadModal}
				>
					{m.members_cancel()}
				</button>
				<button
					class="rounded bg-brand-primary px-4 py-2 text-white hover:opacity-90"
					onclick={() => void submitMedia()}
				>
					{m.upload_send()}
				</button>
			</div>
		{/if}
	</div>
</div>

<style>
	.loader {
		border-top-color: var(--brand-accent);
		animation: spin 0.6s linear infinite;
	}
	@keyframes spin {
		0% {
			transform: rotate(0deg);
		}
		100% {
			transform: rotate(360deg);
		}
	}
</style>
