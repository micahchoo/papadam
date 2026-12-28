<script lang="ts">
	import { archive } from '$lib/api';
	import type { ExtraGroupAnswer, MediaStore, Question } from '$lib/api';
	import SpeakerField from '$lib/components/SpeakerField.svelte';
	import CustomQuestionsFields from '$lib/components/CustomQuestionsFields.svelte';
	import { findProblems, startAnswers, toFormField } from '$lib/custom-questions';
	import type { Answers, Problem } from '$lib/custom-questions';
	import * as m from '$lib/i18n/messages';

	interface Props {
		showEditModal: boolean;
		mediaName: string;
		mediaDescription: string;
		speaker?: string;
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
		speaker = '',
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
	let spoken = $state(speaker);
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
		formData.append('speaker', spoken);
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
		<SpeakerField bind:value={spoken} {groupId} />
		<label class="block text-sm font-medium" for="edit-description">{m.upload_description()}</label>
		<textarea
			id="edit-description"
			bind:value={mediaDescription}
			class="mb-4 w-full rounded border p-2"
		></textarea>
		<CustomQuestionsFields {questions} bind:answers {problems} />
		{#if collectionIsPublic}
			<label class="mb-1 flex items-center gap-3">
				<input type="checkbox" bind:checked={isPublic} class="h-5 w-5" />
				{m.media_public()}
			</label>
			<p class="mb-4 text-sm text-gray-600">{m.media_public_note()}</p>
		{:else}
			<p class="mb-4 text-sm text-gray-600">{m.media_collection_private()}</p>
		{/if}
		<button
			onclick={() => void submitEdit()}
			disabled={saving}
			class="rounded bg-brand-primary px-4 py-2 text-white hover:opacity-90 disabled:opacity-50"
			>{saving ? m.edit_saving() : m.edit_save()}</button
		>
		<button onclick={() => (showEditModal = false)} class="ml-2 rounded bg-gray-300 px-4 py-2"
			>{m.members_cancel()}</button
		>
	</div>
</div>
