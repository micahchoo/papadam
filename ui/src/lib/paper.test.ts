import { describe, expect, it } from 'vitest';
import { clearWriting } from './paper';

describe('clearWriting', () => {
	it('makes a shadow on the paper white and keeps the ink dark, in the light and in the shadow', () => {
		const [w, h] = [200, 200];
		const pixels = new Uint8ClampedArray(w * h * 4).fill(255);
		const ink = (x: number, y: number) => y % 20 < 2 && x > 20 && x < 180;
		for (let y = 0; y < h; y++) {
			for (let x = 0; x < w; x++) {
				// The left side is dark, the right side is bright
				const paper = 90 + (x / w) * 150;
				const i = (y * w + x) * 4;
				pixels[i] = pixels[i + 1] = pixels[i + 2] = ink(x, y) ? paper * 0.5 : paper;
			}
		}
		clearWriting(pixels, w, h);
		const at = (x: number, y: number) => pixels[(y * w + x) * 4] ?? -1;
		for (const x of [30, 100, 170]) {
			expect(at(x, 50)).toBeGreaterThan(230);
			expect(at(x, 60)).toBeLessThan(40);
		}
	});

	it('does not break on black, or on one point', () => {
		const one = new Uint8ClampedArray([0, 0, 0, 255]);
		clearWriting(one, 1, 1);
		expect(one[3]).toBe(255);
	});
});
