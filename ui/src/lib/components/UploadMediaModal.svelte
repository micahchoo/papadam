<script lang="ts">
	import { onDestroy, onMount } from 'svelte';
	import { archive } from '$lib/api';
	import { pollJob } from '$lib/events';
	import type { JobPoller } from '$lib/events';
	import Recorder from '$lib/components/Recorder.svelte';
	import CustomQuestionsFields from '$lib/components/CustomQuestionsFields.svelte';
	import { findProblems, startAnswers, toFormField } from '$lib/custom-questions';
	import type { Answers, Problem } from '$lib/custom-questions';
	import * as m from '$lib/i18n/messages';
	import { canRecord } from '$lib/recorder';
	import { dateLocale, selectedGroupDetails, groupMediaList } from '$lib/stores';
	import { forgetUpload, sendInParts, untilItWorks, WORTH_PARTS } from '$lib/upload-parts';
	import type { Progress } from '$lib/upload-parts';
	import { getQueuedUploads, discardUpload, retryUploads, type QueuedUpload } from '$lib/upload-queue';

	interface Props {
		showUploadModal: boolean;
	}
	let { showUploadModal = $bindable() }: Props = $props();

	let mediaName = $state('');
	let mediaDescription = $state('');
	let tags = $state('');
	let previewUrl = $state('');
	let mediaFile = $state<File | null>(null);
	let uploadState = $state<'idle' | 'uploading' | 'processing' | 'done' | 'error'>('idle');
	let processingStatus = $state('');
	let activePoller: JobPoller | null = null;
	/** Only for a file that is sent in parts */
	let progress = $state<Progress | null>(null);
	let stopper: AbortController | null = null;

	const selectedGroupId = $derived($selectedGroupDetails?.id ?? null);
	const questions = $derived($selectedGroupDetails?.extra_group_questions ?? []);
	let answers = $state<Answers>(startAnswers($selectedGroupDetails?.extra_group_questions ?? []));
	let problems = $state<Record<number, Problem>>({});
	let missing = $state(false);

	let queuedUploads = $state<QueuedUpload[]>([]);

	async function refreshQueue() {
		queuedUploads = await getQueuedUploads();
	}

	async function handleDiscard(id: number) {
		await discardUpload(id);
		await refreshQueue();
	}

	onMount(() => {
		void refreshQueue();
	});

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
		mediaName = '';
		mediaDescription = '';
		tags = '';
		if (previewUrl) URL.revokeObjectURL(previewUrl);
		previewUrl = '';
		uploadState = 'idle';
		processingStatus = '';
	}

	function setFile(file: File) {
		if (previewUrl) URL.revokeObjectURL(previewUrl);
		previewUrl = URL.createObjectURL(file);
		mediaFile = file;
	}

	function handleFileChange(event: Event) {
		const file = (event.target as HTMLInputElement).files?.[0];
		if (file) setFile(file);
	}

	function handleRecorded(file: File) {
		setFile(file);
		// A person who speaks instead of typing can send at once
		mediaName ||= m.record_name({
			date: new Date().toLocaleString($dateLocale, { dateStyle: 'medium', timeStyle: 'short' })
		});
	}

	async function submitMedia() {
		problems = findProblems(questions, answers);
		missing = !mediaFile || !mediaName.trim();
		if (!mediaFile || !selectedGroupId || missing || Object.keys(problems).length > 0) return;
		const formData = new FormData();
		formData.append('name', mediaName);
		formData.append('description', mediaDescription);
		formData.append('tags', tags);
		formData.append('group', String(selectedGroupId));
		if (questions.length > 0) formData.append('extra_group_response', toFormField(answers));

		uploadState = 'uploading';
		progress = null;
		try {
			const file = mediaFile;
			let newMedia;
			if (file.size > WORTH_PARTS) {
				stopper = new AbortController();
				const { signal } = stopper;
				formData.append('upload_id', await sendInParts(file, signal, (p) => (progress = { ...p })));
				// Safe to repeat: the server makes one recording of one upload
				const create = () => archive.create(formData);
				newMedia = (await untilItWorks(create, signal, (waiting) => (progress = { share: 1, waiting }))).data;
				forgetUpload(file);
			} else {
				formData.append('upload', file);
				newMedia = (await archive.create(formData)).data;
			}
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
						processingStatus = status === 'in_progress' ? m.upload_converting() : m.upload_waiting();
					}
				});
			} else {
				// No conversion needed (e.g. unknown media type) — close immediately
				closeUploadModal();
			}
		} catch (err) {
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

		{#if uploadState === 'uploading' || uploadState === 'processing' || uploadState === 'done'}
			<div class="flex flex-col items-center gap-4 py-10">
				{#if uploadState === 'uploading'}
					{#if progress}
						<progress max="1" value={progress.share} aria-label={m.upload_sending()} class="h-3 w-full max-w-sm"></progress>
						<p role="status" class="text-lg">
							{progress.waiting ? m.upload_waiting_network() : m.upload_share({ percent: String(Math.floor(progress.share * 100)) })}
						</p>
						<p class="max-w-sm text-center text-sm text-gray-600">{m.upload_go_on_note()}</p>
						<button class="border border-gray-900 px-6 py-3" onclick={closeUploadModal}>{m.upload_stop()}</button>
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
					<label class="mb-2 block text-sm font-medium text-gray-600" for="upload-name"
						>{m.upload_name()}</label
					>
					<input
						id="upload-name"
						type="text"
						bind:value={mediaName}
						class="mb-4 w-full rounded border border-gray-300 px-4 py-2 focus:outline-none focus:ring focus:ring-blue-200"
					/>
					<label class="mb-2 block text-sm font-medium text-gray-600" for="upload-desc"
						>{m.upload_description()}</label
					>
					<textarea
						id="upload-desc"
						bind:value={mediaDescription}
						class="mb-4 h-28 w-full rounded border border-gray-300 px-4 py-2 focus:outline-none focus:ring focus:ring-blue-200"
					></textarea>
					<label class="mb-2 block text-sm font-medium text-gray-600" for="upload-tags"
						>{m.upload_tags()}</label
					>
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
					<label class="mb-2 block text-sm font-medium text-gray-600" for="upload-file"
						>{canRecord() ? m.record_or_file() : m.upload_file()}</label
					>
					<input
						id="upload-file"
						type="file"
						onchange={handleFileChange}
						class="mb-4 w-full rounded border border-gray-300 px-3 py-2 focus:outline-none"
					/>
					{#if previewUrl}
						<div class="mt-4">
							<video controls src={previewUrl} class="w-full rounded-md shadow-md"
								><track kind="captions" src="" label={m.upload_captions()} /></video
							>
						</div>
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
					onclick={closeUploadModal}>{m.members_cancel()}</button
				>
				<button
					class="rounded bg-brand-primary px-4 py-2 text-white hover:opacity-90"
					onclick={() => void submitMedia()}>{m.upload_send()}</button
				>
			</div>

			{#if queuedUploads.length > 0}
				<div class="mt-6 border-t border-gray-200 pt-4">
					<div class="mb-2 flex items-center justify-between">
						<h3 class="text-sm font-semibold text-gray-500">
							{m.upload_pending({ count: String(queuedUploads.length) })}
						</h3>
						<button
							class="font-body text-xs text-blue-600 hover:underline"
							onclick={() => void retryUploads()}
						>
							{m.upload_retry()}
						</button>
					</div>
					<ul class="space-y-2">
						{#each queuedUploads as upload (upload.id)}
							<li class="flex items-center justify-between rounded bg-amber-50 px-3 py-2 text-sm">
								<span class="truncate text-gray-700">{upload.url}</span>
								<button
									class="ml-2 text-xs text-red-600 hover:underline"
									onclick={() => void handleDiscard(upload.id)}
								>
									{m.upload_discard()}
								</button>
							</li>
						{/each}
					</ul>
				</div>
			{/if}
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
