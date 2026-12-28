import { describe, expect, it } from 'vitest';
import { partOf } from './note-time';
import { showsAt, spotBetween, spotOf, targetOf } from './spot';

describe('a place in a picture', () => {
	const spot = { x: 10, y: 20.5, w: 30, h: 15 };

	it.each([[null], [[3, 6] as [number, number]]])(
		'survives the way to the server and back, with time %s',
		(part) => {
			const target = targetOf(spot, part);
			expect(spotOf(target)).toEqual(spot);
			expect(partOf(target)).toEqual(part);
			// The server keeps 100 letters
			expect(
				targetOf({ x: 88.88, y: 88.88, w: 11.11, h: 11.11 }, [35999.9, 36002.9]).length
			).toBeLessThan(100);
		}
	);

	it.each([
		'',
		't=1,2',
		'xywh=percent:1,2,3',
		'xywh=percent:90,0,50,10',
		'xywh=percent:1,1,0,5',
		'xywh=1,2,3,4',
		'xywh=percent:1,1,1,1.1.1'
	])('is not in "%s"', (target) => {
		expect(spotOf(target)).toBeNull();
	});

	it('is a circle around a touch, and stays inside at the edge', () => {
		const touch = spotBetween({ x: 99, y: 1 }, { x: 99.5, y: 1.2 }, 2);
		expect(touch.x + touch.w).toBeLessThanOrEqual(100);
		expect(touch.y).toBeGreaterThanOrEqual(0);
		// Twice as wide as high: the same length is twice as many percent of the height
		expect(touch.h).toBeCloseTo(touch.w * 2);
	});

	it('is what was drawn, in any direction, also when the finger leaves the picture', () => {
		expect(spotBetween({ x: 50, y: 60 }, { x: 20, y: 30 })).toEqual({ x: 20, y: 30, w: 30, h: 30 });
		expect(spotBetween({ x: 50, y: 50 }, { x: 140, y: -20 })).toEqual({
			x: 50,
			y: 0,
			w: 50,
			h: 50
		});
	});

	it('shows in a video only at its time, and in a picture always', () => {
		expect([2, 4, 7].map((s) => showsAt('t=3,6&xywh=percent:1,1,5,5', s))).toEqual([
			false,
			true,
			false
		]);
		expect(showsAt('xywh=percent:1,1,5,5', 99)).toBe(true);
	});
});
