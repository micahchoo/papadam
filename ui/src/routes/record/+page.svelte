<script lang="ts">
	import { onDestroy } from 'svelte';
	import { resolve } from '$app/paths';
	import { page } from '$app/state';
	import { groups, isAxiosError } from '#lib/api.ts';
	import type { Group } from '#lib/api.ts';
	import CustomQuestionsFields from '#lib/components/CustomQuestionsFields.svelte';
	import Recorder from '#lib/components/Recorder.svelte';
	import SpeakerField from '#lib/components/SpeakerField.svelte';
	import { findProblems, startAnswers, toFormField } from '#lib/custom-questions.ts';
	import type { Answers, Problem } from '#lib/custom-questions.ts';
	import * as m from '#lib/i18n/messages.js';
	import { WaitsInOutbox } from '#lib/outbox.ts';
	import { sendRecording } from '#lib/send-recording.ts';
	import { canAdd, currentUser, dateLocale } from '#lib/stores.ts';
	import type { Progress } from '#lib/upload-parts.ts';

	// Sound first: nothing is asked before it, and only what is needed after it.
	const places = $derived(($currentUser?.groups ?? []).filter((g) => $canAdd(g.id)));
	const asked = $derived(Number(page.url.searchParams.get('in')));
	let chosen = $state(0);
	const place = $derived(
		places.find((g) => g.id === chosen) ?? places.find((g) => g.id === asked) ?? places[0]
	);

	let group = $state.raw<Group | null>(null);
	let answers = $state<Answers>({});
	let problems = $state<Record<number, Problem>>({});
	const placeId = $derived(place?.id);
	$effect(() => {
		const id = placeId;
		group = null;
		if (id)
			void groups.get(id).then(
				({ data }) => {
					if (id !== placeId) return;
					group = data;
					answers = startAnswers(data.extra_group_questions);
				},
				// Without a network the recording still waits in the outbox
				() => undefined
			);
	});

	let file = $state.raw<File | null>(null);
	let sound = $state('');
	let name = $state('');
	let speaker = $state('');
	let stage = $state<'idle' | 'sending' | 'done' | 'waits' | 'failed'>('idle');
	let progress = $state<Progress | null>(null);
	let made = $state('');
	let stopper: AbortController | null = null;

	function recorded(next: File): void {
		forget();
		file = next;
		sound = URL.createObjectURL(next);
		name = m.record_name({
			date: new Date().toLocaleString($dateLocale, { dateStyle: 'medium', timeStyle: 'short' })
		});
		stage = 'idle';
	}
	function forget(): void {
		if (sound) URL.revokeObjectURL(sound);
		sound = '';
		file = null;
	}
	onDestroy(() => {
		stopper?.abort();
		forget();
	});

	async function send(): Promise<void> {
		if (!file || !place || !name.trim()) return;
		const questions = group?.extra_group_questions ?? [];
		problems = findProblems(questions, answers);
		if (Object.keys(problems).length) return;
		const form = new FormData();
		form.append('group', String(place.id));
		form.append('name', name);
		form.append('description', '');
		form.append('speaker', speaker);
		form.append('tags', '');
		if (questions.length) form.append('extra_group_response', toFormField(answers));
		stage = 'sending';
		progress = null;
		stopper = new AbortController();
		try {
			const done = await sendRecording(file, form, stopper.signal, (p) => (progress = p));
			made = resolve(`groups/${place.id}/media/${done.uuid}`);
			stage = 'done';
			forget();
		} catch (error) {
			if (stopper.signal.aborted) return;
			if (error instanceof WaitsInOutbox) {
				stage = 'waits';
				forget();
				return;
			}
			if (!isAxiosError(error)) console.error('[dev] recording not sent', error);
			stage = 'failed';
		}
	}
</script>

<svelte:head><title>{m.nav_record()}</title></svelte:head>

<div class="mx-auto max-w-xl px-4 py-8 font-body">
	<h1>{m.nav_record()}</h1>
	{#if !$currentUser}
		<a href={resolve('auth/login?next=/record')} class="btn btn-main mt-4">{m.nav_login()}</a>
	{:else if !place}
		<p class="my-4 text-lg">{m.quick_nowhere()}</p>
		<a href={resolve('groups')} class="btn btn-main">{m.nav_collections()}</a>
	{:else}
		{#if stage === 'done' || stage === 'waits'}
			<div role="status" class="card mt-4 p-5 text-lg">
				<p>{stage === 'done' ? m.quick_done() : m.quick_waits()}</p>
				{#if made && stage === 'done'}<a href={made} class="btn mt-3">{m.quick_hear()}</a>{/if}
			</div>
		{/if}
		{#if stage === 'sending'}
			<div class="mt-6">
				<p role="status" class="text-lg">
					{progress
						? m.upload_share({ percent: String(Math.floor(progress.share * 100)) })
						: m.upload_sending()}
				</p>
				<progress max="1" value={progress?.share} class="mt-2 h-3 w-full"></progress>
			</div>
		{:else}
			<div class="mt-6">
				{#if file}
					{#if file.type.startsWith('video/')}
						<!-- svelte-ignore a11y_media_has_caption (it was made a moment ago) -->
						<video src={sound} controls class="w-full rounded-card bg-black"></video>
					{:else}<audio src={sound} controls class="w-full"></audio>{/if}
					<form
						class="mt-6"
						onsubmit={(e: SubmitEvent) => {
							e.preventDefault();
							void send();
						}}
					>
						<label class="mb-4 block">
							{m.upload_name()}
							<input bind:value={name} required maxlength="200" class="field mt-1 w-full" />
						</label>
						<SpeakerField bind:value={speaker} groupId={place.id} />
						{#if group}<CustomQuestionsFields
								questions={group.extra_group_questions}
								bind:answers
								{problems}
							/>{/if}
						{@render where()}
						{#if stage === 'failed'}<p role="alert" class="mt-3 text-red-700">
								{m.upload_failed()}
							</p>{/if}
						<div class="mt-6 flex flex-wrap gap-3">
							<button class="btn btn-main flex-1 text-lg">{m.quick_send()}</button>
							<button type="button" class="btn" onclick={forget}>{m.quick_again()}</button>
						</div>
					</form>
				{:else}
					<Recorder onrecorded={recorded} />
					{@render where()}
					<p class="mt-6">
						<a href={resolve(`groups/${place.id}?add=1`)} class="underline">{m.record_or_file()}</a>
					</p>
				{/if}
			</div>
		{/if}
	{/if}
</div>

{#snippet where()}
	<label class="mt-4 block">
		{m.quick_where()}
		<select
			value={place?.id}
			onchange={(e: Event) => (chosen = Number((e.currentTarget as HTMLSelectElement).value))}
			class="field mt-1 w-full"
		>
			{#each places as g (g.id)}<option value={g.id}>{g.name}</option>{/each}
		</select>
	</label>
{/snippet}
