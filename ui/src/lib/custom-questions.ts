/** The questions a collection asks about each recording, and their answers. */

import type { ExtraGroupAnswer, Question } from '#lib/api.ts';

export type Answers = Record<number, string>;
export type Problem = 'required' | 'number';

/** One entry for each question, filled from what the recording already has. */
export function startAnswers(questions: Question[], existing: ExtraGroupAnswer[] = []): Answers {
	const old = new Map(existing.map((a) => [a.question_id, a.response]));
	return Object.fromEntries(questions.map((q) => [q.id, old.get(q.id) ?? '']));
}

/** The same rules as api/papadapi/common/answers.py, which has the last word. */
export function findProblems(questions: Question[], answers: Answers): Record<number, Problem> {
	const problems: Record<number, Problem> = {};
	for (const q of questions) {
		const text = (answers[q.id] ?? '').trim();
		if (!text) {
			if (q.question_mandatory) problems[q.id] = 'required';
		} else if (q.question_type === 'number' && !Number.isFinite(Number(text))) {
			problems[q.id] = 'number';
		}
	}
	return problems;
}

export function toFormField(answers: Answers): string {
	return JSON.stringify({
		answers: Object.entries(answers).map(([id, response]) => ({
			question_id: Number(id),
			response: response.trim()
		}))
	});
}
