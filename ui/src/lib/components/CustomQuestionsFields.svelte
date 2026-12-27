<script lang="ts">
	import type { Question } from '$lib/api';
	import type { Answers, Problem } from '$lib/custom-questions';
	import * as m from '$lib/i18n/messages';

	interface Props {
		questions: Question[];
		answers: Answers;
		problems: Record<number, Problem>;
	}
	let { questions, answers = $bindable(), problems }: Props = $props();

	// The lint parser does not know this rune yet; svelte-check does
	// eslint-disable-next-line @typescript-eslint/no-unsafe-assignment, @typescript-eslint/no-unsafe-call
	const uid = $props.id();
</script>

{#each questions as q (q.id)}
	{@const id = `${uid}-${String(q.id)}`}
	{@const problem = problems[q.id]}
	<div class="mb-4">
		<label for={id} class="mb-1 block text-sm font-medium text-gray-700">
			{q.question}
			{#if q.question_mandatory}<span class="font-normal text-gray-600">({m.questions_required()})</span>{/if}
		</label>
		<input
			{id}
			type="text"
			inputmode={q.question_type === 'number' ? 'decimal' : 'text'}
			bind:value={answers[q.id]}
			aria-required={q.question_mandatory}
			aria-invalid={problem !== undefined}
			aria-describedby={problem ? `${id}-problem` : undefined}
			class="w-full rounded border px-3 py-2 {problem ? 'border-red-700' : 'border-gray-400'}"
		/>
		{#if problem}
			<p id="{id}-problem" class="mt-1 text-sm text-red-700">
				{problem === 'required' ? m.questions_problem_required() : m.questions_problem_number()}
			</p>
		{/if}
	</div>
{/each}
