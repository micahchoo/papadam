import { describe, expect, it } from 'vitest';
import type { Question } from '#lib/api.ts';
import { findProblems, startAnswers, toFormField } from './custom-questions';

const village: Question = {
	id: 1,
	question: 'Village',
	question_type: 'text',
	question_mandatory: true
};
const year: Question = {
	id: 2,
	question: 'Year',
	question_type: 'number',
	question_mandatory: false
};

describe('custom questions', () => {
	it('starts from the answers that the recording has, and only for present questions', () => {
		const old = [village, { ...year, id: 9 }].map((q) => ({
			question_id: q.id,
			question: q.question,
			question_type: q.question_type,
			question_mandatory: q.question_mandatory,
			response: 'old'
		}));
		expect(startAnswers([village, year], old)).toEqual({ 1: 'old', 2: '' });
	});

	it.each(['', '   '])('finds a required question with the answer "%s"', (text) => {
		expect(findProblems([village], { 1: text })).toEqual({ 1: 'required' });
	});

	it.each([
		['1990', {}],
		['-3.5', {}],
		['', {}],
		['many', { 2: 'number' }],
		['1,5', { 2: 'number' }],
		['Infinity', { 2: 'number' }]
	])('judges the number "%s"', (text, expected) => {
		expect(findProblems([year], { 2: text })).toEqual(expected);
	});

	it('sends the form that the server reads', () => {
		expect(JSON.parse(toFormField({ 1: ' Hampi ' }))).toEqual({
			answers: [{ question_id: 1, response: 'Hampi' }]
		});
		expect(JSON.parse(toFormField({}))).toEqual({ answers: [] });
	});
});
