import { describe, expect, it } from 'vitest';
import { byName, spotsOf } from './map-spots';
import type { Placed } from './map-spots';

const at = (name: string, map_x: number | null, map_y: number | null, place = ''): Placed => ({
	uuid: name,
	name,
	speaker: '',
	place,
	map_x,
	map_y
});

describe('the dots on the map', () => {
	it('makes one dot of places that a finger cannot tell apart', () => {
		const spots = spotsOf([at('a', 10, 10), at('b', 11, 11), at('c', 90, 90)]);
		expect(spots.map((s) => s.recordings.map((r) => r.name))).toEqual([['a', 'b'], ['c']]);
	});

	it('keeps a dot at the very edge, and leaves out what has only a name', () => {
		expect(spotsOf([at('edge', 0, 0), at('name', null, null, 'The well')])).toHaveLength(1);
		expect(spotsOf([])).toEqual([]);
	});
});

it('lists places by name, and the ones without a name last', () => {
	const list = byName([
		at('a', 1, 1),
		at('b', 1, 1, 'Well'),
		at('c', 1, 1, 'School'),
		at('d', 1, 1, 'Well')
	]);
	expect(list.map(([name, r]) => [name, r.length])).toEqual([
		['School', 1],
		['Well', 2],
		['', 1]
	]);
});
