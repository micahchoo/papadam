<script lang="ts">
	import { archive } from '#lib/api.ts';
	import type { ExtraGroupAnswer, MediaStore, Question } from '#lib/api.ts';
	import WhenField from '#lib/components/WhenField.svelte';
	import SpeakerField from '#lib/components/SpeakerField.svelte';
	import LanguageField from '#lib/components/LanguageField.svelte';
	import CustomQuestionsFields from '#lib/components/CustomQuestionsFields.svelte';
	import { findProblems, startAnswers, toFormField } from '#lib/custom-questions.ts';
	import type { Answers, Problem } from '#lib/custom-questions.ts';
	import { LICENCES } from '#lib/licences.ts';
	import * as m from '#lib/i18n/messages.js';

	interface Props {
		showEditModal: boolean;
		mediaName: string;
		mediaDescription: string;
		care?: Pick<
			MediaStore,
			'speaker' | 'language' | 'happened' | 'licence' | 'warning' | 'opens_on'
		>;
		groupId: number;
		isPublic?: boolean;
		collectionIsPublic?: boolean;
		questions?: Question[];
		givenAnswers?: ExtraGroupAnswer[];
		recordingUuid: string;
		onSaved?: (saved: MediaStore) => void;
	}
	let {
		showEditModal = $bindable(),
		mediaName = $bindable(),
		mediaDescription = $bindable(),
		care = { speaker: '', happened: '', licence: '', warning: '', opens_on: null },
		groupId,
		isPublic = $bindable(true),
		collectionIsPublic = true,
		questions = [],
		givenAnswers = [],
		recordingUuid,
		onSaved
	}: Props = $props();

	let error = $state('');
	let saving = $state(false);
	// svelte-ignore state_referenced_locally
	let { speaker, happened, licence, warning } = $state({ ...care });
	// svelte-ignore state_referenced_locally
	let language = $state(care.language ?? '');
	// svelte-ignore state_referenced_locally
	let opensOn = $state(care.opens_on ?? '');
	// The day of this place: toISOString alone gives the day in London
	const here = Date.now() - new Date().getTimezoneOffset() * 60_000;
	const tomorrow = new Date(here + 86_400_000).toISOString().slice(0, 10);
	// The window opens fresh each time, so the first values are the right ones
	// svelte-ignore state_referenced_locally
	let answers = $state<Answers>(startAnswers(questions, givenAnswers));
	let problems = $state<Record<number, Problem>>({});

	async function submitEdit() {
		if (!mediaName.trim()) {
			error = m.edit_missing_name();
			return;
		}
		problems = findProblems(questions, answers);
		if (Object.keys(problems).length > 0) return;
		saving = true;
		error = '';
		const formData = new FormData();
		formData.append('name', mediaName);
		formData.append('speaker', speaker);
		formData.append('language', language);
		formData.append('happened', happened);
		formData.append('licence', licence);
		formData.append('warning', warning);
		formData.append('opens_on', isPublic ? '' : opensOn);
		formData.append('description', mediaDescription);
		formData.append('is_public', String(isPublic));
		if (questions.length > 0) formData.append('extra_group_response', toFormField(answers));
		try {
			const { data } = await archive.update(recordingUuid, formData);
			onSaved?.(data);
			showEditModal = false;
		} catch {
			error = m.edit_failed();
		} finally {
			saving = false;
		}
	}
</script>

<div class="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
	<div class="max-h-full w-full max-w-md overflow-y-auto rounded bg-white p-6 shadow-md">
		<h2 class="text-lg font-bold">{m.edit_title()}</h2>
		{#if error}
			<p role="alert" class="mb-3 rounded bg-red-100 px-3 py-2 text-sm text-red-700">{error}</p>
		{/if}
		<label class="mt-4 block text-sm font-medium" for="edit-name">{m.upload_name()}</label>
		<input
			id="edit-name"
			type="text"
			bind:value={mediaName}
			class="mb-4 w-full rounded border p-2"
		/>
		<SpeakerField bind:value={speaker} {groupId} />
		<LanguageField bind:value={language} {groupId} />
		<WhenField bind:value={happened} />
		<label class="block text-sm font-medium" for="edit-description">{m.upload_description()}</label>
		<textarea
			id="edit-description"
			bind:value={mediaDescription}
			class="mb-4 w-full rounded border p-2"></textarea>
		<label class="mb-4 block text-sm font-medium">
			{m.warning_label()}
			<input
				type="text"
				bind:value={warning}
				maxlength="300"
				placeholder={m.warning_example()}
				class="mt-1 w-full rounded border p-2 font-normal"
			/>
		</label>
		<label class="mb-4 block text-sm font-medium">
			{m.licence_label()}
			<select bind:value={licence} class="mt-1 w-full rounded border bg-white p-2 font-normal">
				{#each Object.entries(LICENCES) as [value, name] (value)}<option {value}>
						{name()}
					</option>{/each}
			</select>
		</label>
		<CustomQuestionsFields {questions} bind:answers {problems} />
		{#if collectionIsPublic}
			<label class="mb-1 flex items-center gap-3">
				<input type="checkbox" bind:checked={isPublic} class="h-5 w-5" />
				{m.media_public()}
			</label>
			<p class="mb-4 text-sm text-gray-600">{m.media_public_note()}</p>
			{#if !isPublic}
				<label class="mb-4 block">
					{m.opens_on_label()}
					<input
						type="date"
						bind:value={opensOn}
						min={tomorrow}
						class="mt-1 block rounded border p-2"
					/>
				</label>
			{/if}
		{:else}
			<p class="mb-4 text-sm text-gray-600">{m.media_collection_private()}</p>
		{/if}
		<button onclick={() => void submitEdit()} disabled={saving} class="btn btn-main">
			{saving ? m.edit_saving() : m.edit_save()}
		</button>
		<button onclick={() => (showEditModal = false)} class="ml-2 rounded bg-gray-300 px-4 py-2">
			{m.members_cancel()}
		</button>
	</div>
</div>
