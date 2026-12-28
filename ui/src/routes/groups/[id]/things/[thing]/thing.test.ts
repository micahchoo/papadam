import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/svelte';

const api = vi.hoisted(() => ({
	get: vi.fn(),
	change: vi.fn(),
	remove: vi.fn(),
	restore: vi.fn(),
	setRecordings: vi.fn(),
	addStep: vi.fn(),
	orderSteps: vi.fn(),
	removeStep: vi.fn()
}));
vi.mock('#lib/api.ts', () => ({
	things: api,
	archive: { search: vi.fn().mockResolvedValue({ data: { results: [] } }) },
	isAxiosError: (e: { response?: unknown }) => Boolean(e.response)
}));
vi.mock('$app/navigation', () => ({ goto: vi.fn() }));

import { page } from '$app/state';
import * as m from '#lib/i18n/messages.js';
import Page from './+page.svelte';

const step = (id: number, more = {}) => ({
	id,
	text: `Do ${id}`,
	picture: '',
	voice: '',
	...more
});
const recording = {
	uuid: 'r1',
	name: 'Story',
	group: { id: 5, name: 'Voices' },
	created_at: '2026-01-01T00:00:00Z',
	upload: 'x.mp3',
	file_extension: 'audio/mpeg',
	tags: []
};
const recipe = (more = {}) => ({
	uuid: 't1',
	kind: 'recipe',
	name: 'Ragi mudde',
	text: 'Ragi\n\nWater',
	picture: '',
	voice: '',
	is_public: true,
	group: 5,
	group_name: 'Voices',
	may_change: true,
	recordings: [recording],
	steps: [step(1), step(2)],
	...more
});

beforeEach(() => {
	vi.resetAllMocks();
	Object.assign(page, { params: { id: '5', thing: 't1' } });
	api.get.mockResolvedValue({ data: recipe() });
	api.setRecordings.mockResolvedValue({ data: recipe({ recordings: [] }) });
});
afterEach(() => vi.useRealTimers());

const cook = async () => {
	render(Page);
	await fireEvent.click(await screen.findByRole('button', { name: /Cook with this/ }));
	return screen.getByRole('dialog');
};

describe('one thing', () => {
	it('goes through a recipe by touching the step, and ends with a word', async () => {
		await cook();
		await fireEvent.click(screen.getByRole('button', { name: /Do 1/ }));
		await fireEvent.click(screen.getByRole('button', { name: /Do 2/ }));
		expect(screen.getByText(m.cook_done())).toBeInTheDocument();
	});

	it('goes on by itself only when asked', async () => {
		vi.useFakeTimers({ shouldAdvanceTime: true });
		const kitchen = await cook();
		const now = (n: number) => m.step_number({ number: String(n), count: '2' });
		await vi.advanceTimersByTimeAsync(200_000);
		expect(kitchen).toHaveTextContent(now(1));
		await fireEvent.change(screen.getByRole('combobox'), { target: { value: '15' } });
		await vi.advanceTimersByTimeAsync(16_000);
		expect(kitchen).toHaveTextContent(now(2));
	});

	it('takes a recording away from the thing, not from the archive', async () => {
		render(Page);
		await fireEvent.click(await screen.findByLabelText(m.thing_unlink({ name: 'Story' })));
		expect(api.setRecordings).toHaveBeenCalledWith('t1', []);
		expect(screen.queryByText('Story')).not.toBeInTheDocument();
	});

	it('gives a visitor nothing to change', async () => {
		api.get.mockResolvedValue({ data: recipe({ may_change: false }) });
		render(Page);
		await screen.findByRole('heading', { name: 'Ragi mudde' });
		expect(screen.queryByRole('button', { name: m.delete_confirm() })).not.toBeInTheDocument();
		expect(screen.queryByText(m.step_add())).not.toBeInTheDocument();
	});

	it('says that it is gone, and nothing else, for a wrong address', async () => {
		api.get.mockRejectedValue({ response: { status: 404 } });
		render(Page);
		expect(await screen.findByRole('alert')).toHaveTextContent(m.thing_gone());
	});
});
