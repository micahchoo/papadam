import { describe, expect, it } from 'vitest';
import { COLOURS, markOf } from './mark';

describe('markOf', () => {
	it('gives neighbours in a list different colours and shapes, always the same ones', () => {
		const [a, b] = [markOf({ id: 7 }), markOf({ id: 8, mark: {} })];
		expect(a.colour).not.toBe(b.colour);
		expect(a.shape).not.toBe(b.shape);
		expect(markOf({ id: 7 })).toEqual(a);
	});

	it('uses what a keeper chose, also the first colour', () => {
		const chosen = { colour: 0, shape: 'star', picture: '🥁' } as const;
		expect(markOf({ id: 7, mark: chosen })).toEqual(chosen);
	});

	it('survives a mark from a newer server', () => {
		const odd = markOf({ id: 7, mark: { colour: COLOURS.length, shape: 'cloud' as 'star' } });
		expect(odd).toEqual(markOf({ id: 7 }));
	});
});
