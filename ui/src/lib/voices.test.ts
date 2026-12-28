import { describe, expect, it } from 'vitest';
import { goOnAt, partsOfPerson, translationDue } from './note-time.ts';

const voice = (uuid: string, from: number, to: number) => ({
	uuid,
	media_target: `t=${from},${to}`,
	src: 'x',
	author: '',
	language: 'Hindi'
});

describe('a translation in place of the recording', () => {
	const said = [voice('one', 0, 4.2), voice('two', 4.2, 9)];

	it('begins with its sentence, also the first and one directly after another', () => {
		expect(translationDue(said, 0, 0.2)?.uuid).toBe('one');
		// A browser goes to 4.2 and says 4.2000001
		expect(translationDue(said, 4.2000001, 4.4)?.uuid).toBe('two');
	});

	it('is silent in the middle of a sentence and after a jump', () => {
		expect(translationDue(said, 2, 2.2)).toBeUndefined();
		expect(translationDue(said, 1, 60)).toBeUndefined();
		expect(translationDue(said, 60, 1)).toBeUndefined();
	});

	it('never sends the player back to the same second for ever', () => {
		expect(translationDue([voice('slip', 5, 5)], 4.9, 5.1)).toBeUndefined();
		expect(
			translationDue([{ ...voice('x', 0, 1), media_target: 'nonsense' }], 0, 1)
		).toBeUndefined();
	});
});

describe('one person of a circle', () => {
	const turns = [
		{ start: 0, name: 'Asha' },
		{ start: 10, name: 'Ravi' },
		{ start: 20, name: 'Asha' },
		{ start: 30, name: 'Ravi' }
	];

	it('is heard from the start of a turn until somebody else begins', () => {
		expect(partsOfPerson(turns, 'Asha')).toEqual([
			[0, 10],
			[20, 30]
		]);
		expect(partsOfPerson(turns, 'Ravi').at(-1)).toEqual([30, Infinity]);
		expect(partsOfPerson(turns, 'Nobody')).toEqual([]);
	});

	it('goes on at the next turn, and ends after the last', () => {
		const asha = partsOfPerson(turns, 'Asha');
		expect(goOnAt(asha, 5)).toBe(5);
		expect(goOnAt(asha, 10)).toBe(20);
		expect(goOnAt(asha, 30)).toBeNull();
	});
});
