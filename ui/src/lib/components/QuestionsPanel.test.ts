import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/svelte';
import type { Group } from '#lib/api.ts';

const { groups } = vi.hoisted(() => ({
	groups: { addQuestion: vi.fn(), updateQuestion: vi.fn(), removeQuestion: vi.fn() }
}));
vi.mock('#lib/api.ts', () => ({ groups }));

import QuestionsPanel from './QuestionsPanel.svelte';

const group = {
	id: 4,
	extra_group_questions: [
		{ id: 7, question: 'Village', question_type: 'text', question_mandatory: true }
	]
} as unknown as Group;

const show = () => {
	const onchange = vi.fn();
	render(QuestionsPanel, { group, onchange });
	return onchange;
};

beforeEach(() => vi.clearAllMocks());

describe('QuestionsPanel', () => {
	it('adds a question and hands over the new collection', async () => {
		groups.addQuestion.mockResolvedValue({ data: group });
		const onchange = show();
		await fireEvent.input(screen.getByLabelText('New question'), { target: { value: ' Year ' } });
		await fireEvent.change(screen.getByLabelText('Kind of answer'), {
			target: { value: 'number' }
		});
		await fireEvent.click(screen.getByText('Add question'));
		expect(groups.addQuestion).toHaveBeenCalledWith(4, {
			question: 'Year',
			type: 'number',
			mandatory: false
		});
		await waitFor(() => expect(onchange).toHaveBeenCalledWith(group));
	});

	it('keeps the old answers unless the keeper says otherwise', async () => {
		groups.removeQuestion.mockResolvedValue({ data: group });
		show();
		await fireEvent.click(screen.getByLabelText('Remove the question Village'));
		expect(groups.removeQuestion).not.toHaveBeenCalled();
		await fireEvent.click(screen.getByText('Remove'));
		expect(groups.removeQuestion).toHaveBeenCalledWith(4, 7, false);
	});

	it('keeps what was typed when the server refuses', async () => {
		groups.addQuestion.mockRejectedValue(new Error('500'));
		const onchange = show();
		const field = screen.getByLabelText<HTMLInputElement>('New question');
		await fireEvent.input(field, { target: { value: 'Year' } });
		await fireEvent.click(screen.getByText('Add question'));
		expect(await screen.findByRole('alert')).toBeInTheDocument();
		expect(field.value).toBe('Year');
		expect(onchange).not.toHaveBeenCalled();
	});
});
