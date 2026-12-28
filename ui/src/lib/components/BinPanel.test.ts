import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/svelte';

const api = vi.hoisted(() => ({
	archive: { restore: vi.fn() },
	annotations: { restore: vi.fn() },
	things: { restore: vi.fn() },
	toDos: { restore: vi.fn() },
	mediaRelation: { bin: vi.fn() }
}));
vi.mock('#lib/api.ts', () => api);
vi.mock('#lib/stores.ts', async () => ({
	dateLocale: (await import('svelte/store')).readable('en')
}));

import BinPanel from './BinPanel.svelte';

const recording = { uuid: 'r1', name: 'Harvest song', delete_at: '2026-02-01T00:00:00Z' };
const note = {
	uuid: 'n1',
	annotation_text: '<p>The <b>second</b> verse</p>',
	created_at: '2026-01-01T00:00:00Z',
	delete_at: '2026-02-01T00:00:00Z'
};
const onrestored = vi.fn();

async function open() {
	const { container } = render(BinPanel, { groupId: 4, onrestored });
	const panel = container.querySelector('details') as HTMLDetailsElement;
	panel.open = true;
	await fireEvent(panel, new Event('toggle'));
}

beforeEach(() => {
	vi.resetAllMocks();
	api.mediaRelation.bin.mockResolvedValue({
		data: {
			recordings: [recording],
			notes: [note],
			things: [{ uuid: 't1', name: 'Clay pot', delete_at: null }],
			to_do: [{ uuid: 'd1', name: 'Dry well', delete_at: null }]
		}
	});
});

describe('BinPanel', () => {
	it('shows a note as words, not as code', async () => {
		await open();
		expect(await screen.findByText(/The second verse/)).toBeInTheDocument();
	});

	it('puts each thing back where it came from', async () => {
		await open();
		await fireEvent.click((await screen.findAllByText('Put back'))[1] as HTMLElement);
		await waitFor(() => expect(onrestored).toHaveBeenCalled());
		expect(api.annotations.restore).toHaveBeenCalledWith('n1');
		expect(api.archive.restore).not.toHaveBeenCalled();
	});

	it('gives a thing and a to-do back to their own part', async () => {
		await open();
		const buttons = await screen.findAllByText('Put back');
		await fireEvent.click(buttons[2] as HTMLElement);
		await waitFor(() => expect(api.things.restore).toHaveBeenCalledWith('t1'));
		await fireEvent.click(screen.getAllByText('Put back')[3] as HTMLElement);
		await waitFor(() => expect(api.toDos.restore).toHaveBeenCalledWith('d1'));
	});

	it('keeps the list and says so when it did not work', async () => {
		api.archive.restore.mockRejectedValue(new Error('500'));
		await open();
		await fireEvent.click((await screen.findAllByText('Put back'))[0] as HTMLElement);
		expect(await screen.findByRole('alert')).toBeInTheDocument();
		expect(screen.getByText('Harvest song')).toBeInTheDocument();
		expect(onrestored).not.toHaveBeenCalled();
	});

	it('looks again each time it opens', async () => {
		await open();
		await screen.findByText('Harvest song');
		await fireEvent(document.querySelector('details') as HTMLElement, new Event('toggle'));
		expect(api.mediaRelation.bin).toHaveBeenCalledTimes(2);
	});
});
