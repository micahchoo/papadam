import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/svelte';
import * as m from '$lib/i18n/messages';

const { getGroup, allRecordings } = vi.hoisted(() => ({
	getGroup: vi.fn(),
	allRecordings: vi.fn()
}));
vi.mock('$app/stores', async () => {
	const { readable } = await import('svelte/store');
	return { page: readable({ params: { id: '3' } }) };
});
vi.mock('$app/paths', () => ({ base: '' }));
vi.mock('$lib/api', () => ({ groups: { get: getGroup } }));
vi.mock('$lib/keep', () => ({ allRecordings }));
import Labels from './+page.svelte';

const recordings = [
	{ uuid: 'a', name: 'Rain song', is_public: true },
	{ uuid: 'b', name: 'Family secret', is_public: false }
];
const show = (is_public: boolean): void => {
	getGroup.mockResolvedValue({ data: { id: 3, name: 'Songs', is_public } });
	render(Labels);
};
const code = (name: string): HTMLElement | null =>
	screen.queryByRole('img', { name: m.labels_code({ name }) });

describe('labels to print', () => {
	beforeEach(() => allRecordings.mockResolvedValue(recordings));

	it('makes a code only for what a visitor can open', async () => {
		show(true);
		await screen.findByRole('checkbox', { name: 'Rain song' });
		expect(code('Rain song')).toBeInTheDocument();
		expect(code('Family secret')).toBeNull();
	});

	it('makes none for a private collection, and says why', async () => {
		show(false);
		expect(await screen.findByText(m.labels_none())).toBeInTheDocument();
		expect(code('Rain song')).toBeNull();
	});

	it('leaves out a recording that the person does not want', async () => {
		show(true);
		await fireEvent.click(await screen.findByRole('checkbox', { name: 'Rain song' }));
		expect(code('Rain song')).toBeNull();
		expect(screen.getByRole('button', { name: m.labels_print() })).toBeDisabled();
	});

	it('says so when the server does not answer', async () => {
		getGroup.mockRejectedValue(new Error('offline'));
		render(Labels);
		expect(await screen.findByRole('alert')).toHaveTextContent(m.collection_failed());
	});
});
