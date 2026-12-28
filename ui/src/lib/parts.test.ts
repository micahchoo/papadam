import { describe, expect, it } from 'vitest';
import { partIn, partsOfCollection, partsOfRecording } from '#lib/parts.ts';

const MOST = 3;

describe('the parts of a page', () => {
	it('are never more than three, for anybody', () => {
		for (const member of [true, false])
			for (const keeper of [true, false])
				expect(partsOfCollection({ member, keeper }).length).toBeLessThanOrEqual(MOST);
		for (const plays of [true, false])
			expect(partsOfRecording({ plays }).length).toBeLessThanOrEqual(MOST);
	});

	it('offer no work to a person who may not do it', () => {
		const visitor = partsOfCollection({ member: false, keeper: false });
		expect(visitor.map((p) => p.id)).not.toContain('care');
		expect(partIn(visitor, 'care')).toBe(visitor[0]?.id);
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
