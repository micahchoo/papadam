import { describe, expect, it } from 'vitest';
import { columns } from './activity';

const row = (created_date: string, total = 1) => ({ created_date, total });
const sum = (list: { total: number }[]) => list.reduce((n, c) => n + c.total, 0);
const at = (day: string) => new Date(`${day}T15:00:00Z`);

describe('columns', () => {
	it('has none when nothing ever arrived', () => {
		expect(columns([]).columns).toEqual([]);
	});

	it('shows quiet days up to today as empty columns', () => {
		const { unit, columns: list } = columns(
			[row('2026-03-01', 2), row('2026-03-03')],
			at('2026-03-05')
		);
		expect(unit).toBe('day');
		expect(list.map((c) => c.total)).toEqual([2, 0, 1, 0, 0]);
	});

	it.each([
		['2026-02-20', 'day'],
		['2025-12-01', 'week'],
		['2024-06-15', 'month'],
		['2015-06-15', 'year']
	])('a history from %s is counted per %s, fits on a phone and loses nothing', (first, unit) => {
		const rows = [row(first, 5), row('2026-02-28', 2), row('2026-03-05', 3)];
		const result = columns(rows, at('2026-03-05'));
		expect(result.unit).toBe(unit);
		expect(sum(result.columns)).toBe(sum(rows));
		expect(result.columns.length).toBeLessThanOrEqual(37);
		expect(result.columns[0]?.total).toBeGreaterThanOrEqual(5);
	});

	it('keeps an item that the server dates later than this clock', () => {
		expect(sum(columns([row('2026-03-06')], at('2026-03-05')).columns)).toBe(1);
	});
});
