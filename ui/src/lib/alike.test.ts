import { describe, expect, it } from 'vitest';
import { alike } from './alike';

const found = (...names: string[]): string[][] =>
	alike(names.map((name) => ({ name }))).map((g) => g.map((t) => t.name));

describe('tags that are probably one word', () => {
	it.each([
		['another ending', ['song', 'rain', 'songs']],
		['a space or a line', ['folk song', 'rain', 'folk-song']],
		['a letter that slipped', ['marriage', 'rain', 'mariage']],
		['Hindi letters', ['त्योहार गीत', 'rain', 'त्योहार  गीत']]
	])('%s', (_, [a = '', other = '', b = '']) => {
		expect(found(a, other, b)).toEqual([[a, b]]);
	});

	it('leaves other words alone', () => {
		expect(found('rain', 'ruin', 'train', 'as', 'a', 'village 1', 'village 2')).toEqual([]);
		expect(found()).toEqual([]);
	});
});
