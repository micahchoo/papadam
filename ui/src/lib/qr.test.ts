import { createHash } from 'node:crypto';
import { describe, expect, it } from 'vitest';
import { qrCode } from './qr';

const picture = (text: string) =>
	createHash('sha256')
		.update(
			qrCode(text)
				.map((row) => row.map(Number).join(''))
				.join('\n')
		)
		.digest('hex')
		.slice(0, 16);

describe('QR code', () => {
	// Pictures that zbar, a real scanner, read back as the same text
	it.each([
		[10, 'd7b253c7a716cbef'],
		[60, 'a95340a4ffd0a195'],
		[130, 'c27917c8f73db04e'],
		[213, '3a04cacc6e340345']
	])('the picture of %i bytes is the one that a scanner read', (length, seen) => {
		expect(picture('ab/'.repeat(99).slice(0, length))).toBe(seen);
	});

	it('refuses a text that does not fit, and never cuts it', () => {
		expect(() => qrCode('ಅ'.repeat(72))).toThrow();
	});
});
