import { expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/svelte';

const { list } = vi.hoisted(() => ({ list: vi.fn() }));
vi.mock('#lib/api.ts', () => ({ archive: { list } }));

import { answersByHand } from '../../../tests/mocks/answers';
import RecordingPicker from './RecordingPicker.svelte';

const recording = (name: string) => ({
	uuid: name,
	name,
	file_extension: 'audio/mpeg',
	tags: [],
	group: { id: 1, name: 'Songs' }
});

it('keeps the newer search when the answer to an earlier one is late', async () => {
	const answers = answersByHand();
	list.mockImplementation(answers.ask);
	render(RecordingPicker, { label: 'Find', onchoose: vi.fn() });
	for (const value of ['river', 'rain']) {
		await fireEvent.input(screen.getByRole('searchbox'), { target: { value } });
		await fireEvent.submit(screen.getByRole('search'));
	}
	await answers.give(1, { results: [recording('Song of rain')] });
	await answers.give(0, { results: [recording('Song of the river')] });
	expect(screen.getByText('Song of rain')).toBeTruthy();
	expect(screen.queryByText('Song of the river')).toBeNull();
});
