import { describe, expect, it } from 'vitest';
import type { Annotation } from '#lib/api.ts';
import { inOrder } from './talk';

const note = (id: number, reply_to: number | null, created_at: string): Annotation =>
	({ id, uuid: `n${id}`, reply_to, created_at }) as Annotation;
const order = (notes: Annotation[], first: string): string[] =>
	inOrder(notes, first).map((n) => n.uuid);

describe('a talk from start to end', () => {
	it('puts each answer after what it answers, the oldest first', () => {
		const notes = [
			note(4, 1, '2026-01-04'),
			note(3, 2, '2026-01-05'),
			note(1, null, '2026-01-01'),
			note(2, 1, '2026-01-02'),
			note(9, null, '2026-01-01')
		];
		expect(order(notes, 'n1')).toEqual(['n1', 'n2', 'n3', 'n4']);
	});

	it('is empty when the note is gone', () => {
		expect(order([note(1, null, 'x')], 'n7')).toEqual([]);
	});

	it('ends also when damaged data goes in a circle', () => {
		expect(order([note(1, 2, 'a'), note(2, 1, 'b')], 'n1')).toEqual(['n1', 'n2']);
	});
});
