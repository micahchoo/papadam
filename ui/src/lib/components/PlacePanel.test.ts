import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/svelte';

const { archive } = vi.hoisted(() => ({ archive: { setPlace: vi.fn() } }));
vi.mock('#lib/api.ts', () => ({ archive }));

import type { MediaStore } from '#lib/api.ts';
import * as m from '#lib/i18n/messages.js';
import PlacePanel from './PlacePanel.svelte';

const recording = (map_picture: string, over: Partial<MediaStore> = {}) =>
	({
		uuid: 'u1',
		place: '',
		map_x: null,
		map_y: null,
		group: { id: 1, map_picture },
		...over
	}) as MediaStore;

async function open(r: MediaStore, onchange = vi.fn()) {
	render(PlacePanel, { recording: r, onchange });
	await fireEvent.click(screen.getByText(m.place_title()));
	await screen.findByLabelText(m.place_name());
	return onchange;
}
const save = () => fireEvent.click(screen.getByText(m.edit_save()));

beforeEach(() => vi.clearAllMocks());

describe('PlacePanel', () => {
	it('stores the spot that a finger touched, in percent of the map', async () => {
		archive.setPlace.mockResolvedValue({ data: { uuid: 'changed' } });
		const onchange = await open(recording('/map.jpg'));
		expect(
			screen.queryByLabelText(m.place_touch()),
			'nothing to touch before the map is seen'
		).toBeNull();
		await fireEvent.load(screen.getByAltText(m.map_title()));
		const map = screen.getByLabelText(m.place_touch());
		vi.spyOn(map, 'getBoundingClientRect').mockReturnValue({
			left: 100,
			top: 50,
			width: 400,
			height: 200
		} as DOMRect);
		await fireEvent.click(map, { clientX: 200, clientY: 150 });
		await fireEvent.input(screen.getByLabelText(m.place_name()), {
			target: { value: ' The well ' }
		});
		await save();
		expect(archive.setPlace).toHaveBeenCalledWith('u1', {
			place: 'The well',
			map_x: 25,
			map_y: 50
		});
		await vi.waitFor(() => expect(onchange).toHaveBeenCalledWith({ uuid: 'changed' }));
	});

	it('takes a name when the collection has no map', async () => {
		await open(recording(''));
		expect(screen.queryByLabelText(m.place_touch())).toBeNull();
	});

	it('says so when the picture of the map does not come', async () => {
		await open(recording('/map.jpg'));
		await fireEvent.error(screen.getByAltText(m.map_title()));
		expect(screen.getByRole('alert')).toHaveTextContent(m.map_failed());
	});

	it('takes a place off the map', async () => {
		archive.setPlace.mockResolvedValue({ data: {} });
		await open(recording('/map.jpg', { place: 'Shrine', map_x: 3, map_y: 4 }));
		await fireEvent.click(screen.getByText(m.place_no_spot()));
		await save();
		expect(archive.setPlace).toHaveBeenCalledWith('u1', {
			place: 'Shrine',
			map_x: null,
			map_y: null
		});
	});

	it('says so when it was not stored, and keeps the words', async () => {
		archive.setPlace.mockRejectedValue(new Error('away'));
		const onchange = await open(recording(''));
		await fireEvent.input(screen.getByLabelText(m.place_name()), { target: { value: 'The well' } });
		await save();
		expect(await screen.findByRole('alert')).toHaveTextContent(m.exhibits_not_changed());
		expect(screen.getByLabelText(m.place_name())).toHaveValue('The well');
		expect(onchange).not.toHaveBeenCalled();
	});
});
