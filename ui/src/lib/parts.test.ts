import { describe, expect, it } from 'vitest';
import { partIn, partsOfCollection, partsOfRecording } from '#lib/parts.ts';

const MOST = 3;

describe('the parts of a page', () => {
	it('are never more than three, for anybody', () => {
		for (const mayAdd of [true, false])
			for (const many of [0, 9])
				expect(partsOfCollection({ things: many, toDo: many, mayAdd }).length).toBeLessThanOrEqual(
					MOST
				);
		for (const plays of [true, false])
			expect(partsOfRecording({ plays }).length).toBeLessThanOrEqual(MOST);
	});

	it('show an empty part only to a person who can put something in it', () => {
		const ids = (mayAdd: boolean, things: number) =>
			partsOfCollection({ things, toDo: 0, mayAdd }).map((p) => p.id);
		expect(ids(false, 0)).toEqual(['listen']);
		expect(ids(false, 1)).toEqual(['listen', 'things']);
		expect(ids(true, 0)).toEqual(['listen', 'things', 'to-do']);
	});

	it('offer no words for a picture', () => {
		expect(partsOfRecording({ plays: false }).map((p) => p.id)).not.toContain('words');
	});

	it('come from the address, and an unknown one leads to the first', () => {
		const parts = partsOfRecording({ plays: true });
		expect(partIn(parts, 'about')).toBe('about');
		expect(partIn(parts, '\0')).toBe(parts[0]?.id);
		expect(partIn([], null)).toBe('');
	});
});
