import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/svelte';
import { AxiosError } from 'axios';
import type { AxiosResponse } from 'axios';

const groups = vi.hoisted(() => ({ table: vi.fn(), sendTable: vi.fn() }));
vi.mock('#lib/api.ts', async () => ({
	groups,
	isAxiosError: (await import('axios')).isAxiosError
}));

import * as m from '#lib/i18n/messages.js';
import FillTable from './FillTable.svelte';

const change = {
	uuid: 'a',
	name: 'REC_001',
	changes: [{ what: 'Name', old: 'REC_001', new: 'Rain' }]
};
const bring = () =>
	fireEvent.change(screen.getByLabelText(m.table_send()), {
		target: { files: [new File(['x'], 't.csv')] }
	});

beforeEach(() => vi.resetAllMocks());

describe('FillTable', () => {
	it('shows the changes first, and stores them only when asked', async () => {
		const onstored = vi.fn().mockResolvedValue(undefined);
		groups.sendTable.mockImplementation((_id, _file, stored: boolean) =>
			Promise.resolve({ data: { changed: [change], problems: [], stored } })
		);
		render(FillTable, { groupId: 1, onstored });
		await bring();
		expect(await screen.findByText('Rain')).toBeInTheDocument();
		expect(groups.sendTable.mock.calls.map((c) => c[2] as boolean)).toEqual([false]);
		expect(onstored).not.toHaveBeenCalled();
		await fireEvent.click(screen.getByText(m.table_store()));
		expect(await screen.findByText(new RegExp(m.table_stored({ count: '1' })))).toBeInTheDocument();
		expect(onstored).toHaveBeenCalledOnce();
		expect(screen.queryByText(m.table_store())).toBeNull();
	});

	it('names each wrong row, and offers nothing to store when nothing changes', async () => {
		groups.sendTable.mockResolvedValue({
			data: {
				changed: [],
				problems: [{ row: 7, name: 'x.mp3', problem: 'not_found' }],
				stored: false
			}
		});
		render(FillTable, { groupId: 1, onstored: vi.fn() });
		await bring();
		expect(await screen.findByText(/7.*x\.mp3/)).toHaveTextContent(m.table_not_found());
		expect(screen.queryByText(m.table_store())).toBeNull();
	});

	it.each([
		[400, { file: ['not_a_table'] }, m.table_not_a_table],
		[400, { file: 'too_long' }, m.table_too_big],
		[500, {}, m.error_generic]
	])('says what is wrong with the file (%s)', async (status, data, words) => {
		groups.sendTable.mockRejectedValue(
			new AxiosError('no', undefined, undefined, undefined, { status, data } as AxiosResponse)
		);
		render(FillTable, { groupId: 1, onstored: vi.fn() });
		await bring();
		expect(await screen.findByRole('alert')).toHaveTextContent(words());
	});
});
