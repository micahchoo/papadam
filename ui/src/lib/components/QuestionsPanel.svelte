<script lang="ts">
	import { groups } from '#lib/api.ts';
	import type { Group, QuestionType } from '#lib/api.ts';
	import * as m from '#lib/i18n/messages.js';

	const { group, onchange }: { group: Group; onchange: (group: Group) => void } = $props();

	// The lint parser does not know this rune yet; svelte-check does

	const uid = $props.id();
	let text = $state('');
	let kind = $state<QuestionType>('text');
	let required = $state(false);
	let fillOld = $state(false);
	let oldAnswer = $state('');
	let renaming = $state<number | null>(null);
	let newText = $state('');
	let removing = $state<number | null>(null);
	let removeAnswers = $state(false);
	let busy = $state(false);
	let error = $state('');

	async function change(action: () => Promise<{ data: Group }>): Promise<void> {
		busy = true;
		error = '';
		try {
			onchange((await action()).data);
			text = oldAnswer = '';
			required = fillOld = removeAnswers = false;
			renaming = removing = null;
		} catch {
			error = m.error_generic();
		} finally {
			busy = false;
		}
	}

	function add(): Promise<void> {
		return change(() =>
			groups.addQuestion(group.id, {
				question: text.trim(),
				type: kind,
				mandatory: required,
				...(fillOld ? { add_default_value: true, default_value: oldAnswer.trim() } : {})
			})
		);
	}
</script>

<section class="mt-6 border-t border-gray-300 pt-4 font-body text-sm" aria-labelledby="{uid}-title">
	<h3 id="{uid}-title" class="font-heading text-base font-bold">{m.questions_title()}</h3>
	<p class="mb-3 text-gray-600">{m.questions_note()}</p>

	<ul class="divide-y divide-gray-200">
		{#each group.extra_group_questions as q (q.id)}
			<li class="py-2">
				{#if renaming === q.id}
					<form
						class="flex flex-wrap gap-2"
						onsubmit={(e: SubmitEvent) => {
							e.preventDefault();
							void change(() => groups.updateQuestion(group.id, q.id, newText.trim()));
						}}
					>
						<input
							type="text"
							required
							aria-label={m.questions_text()}
							bind:value={newText}
							class="min-w-0 flex-1 border border-gray-400 px-2 py-1.5"
						/>
						<button
							type="submit"
							disabled={busy}
							class="bg-brand-primary px-3 py-1.5 text-white disabled:opacity-50"
						>
							{m.questions_save()}
						</button>
						<button type="button" class="px-2 underline" onclick={() => (renaming = null)}>
							{m.members_cancel()}
						</button>
					</form>
				{:else if removing === q.id}
					<p>{m.questions_remove_ask({ question: q.question })}</p>
					<label class="my-2 flex items-center gap-2">
						<input type="checkbox" bind:checked={removeAnswers} class="h-5 w-5" />
						{m.questions_remove_answers()}
					</label>
					<button
						disabled={busy}
						class="border border-red-700 px-3 py-1.5 text-red-700"
						onclick={() => void change(() => groups.removeQuestion(group.id, q.id, removeAnswers))}
					>
						{m.questions_remove()}
					</button>
					<button class="px-3 underline" onclick={() => (removing = null)}>
						{m.members_cancel()}
					</button>
				{:else}
					<div class="flex items-center gap-3">
						<span class="min-w-0 flex-1 break-words">
							{q.question}
							<span class="text-gray-600">
								{q.question_type === 'number'
									? m.questions_type_number()
									: m.questions_type_text()}{q.question_mandatory
									? `, ${m.questions_required()}`
									: ''}
							</span>
						</span>
						<button
							class="py-1 underline"
							aria-label={m.questions_rename_one({ question: q.question })}
							onclick={() => {
								renaming = q.id;
								newText = q.question;
							}}
						>
							{m.questions_rename()}
						</button>
						<button
							class="py-1 text-red-700 underline"
							aria-label={m.questions_remove_one({ question: q.question })}
							onclick={() => {
								removing = q.id;
								removeAnswers = false;
							}}
						>
							{m.questions_remove()}
						</button>
					</div>
				{/if}
			</li>
		{/each}
	</ul>

	<form
		class="mt-3 space-y-3 bg-gray-100 p-3"
		onsubmit={(e: SubmitEvent) => {
			e.preventDefault();
			if (text.trim()) void add();
		}}
	>
		<label class="block">
			{m.questions_new()}
			<input
				type="text"
				required
				placeholder={m.questions_example()}
				bind:value={text}
				class="mt-1 block w-full border border-gray-400 bg-white px-3 py-2"
			/>
		</label>
		<label class="block">
			{m.questions_type()}
			<select bind:value={kind} class="mt-1 block border border-gray-400 bg-white px-3 py-2">
				<option value="text">{m.questions_type_text()}</option>
				<option value="number">{m.questions_type_number()}</option>
			</select>
		</label>
		<label class="flex items-center gap-2">
			<input type="checkbox" bind:checked={required} class="h-5 w-5" />
			{m.questions_make_required()}
		</label>
		<label class="flex items-center gap-2">
			<input type="checkbox" bind:checked={fillOld} class="h-5 w-5" />
			{m.questions_fill_old()}
		</label>
		{#if fillOld}
			<label class="block">
				{m.questions_old_answer()}
				<input
					type="text"
					bind:value={oldAnswer}
					class="mt-1 block w-full border border-gray-400 bg-white px-3 py-2"
				/>
			</label>
		{/if}
		<button
			type="submit"
			disabled={busy}
			class="bg-brand-primary px-4 py-2 text-white disabled:opacity-50"
		>
			{m.questions_add()}
		</button>
	</form>
	{#if error}<p role="alert" class="mt-2 text-red-700">{error}</p>{/if}
</section>
