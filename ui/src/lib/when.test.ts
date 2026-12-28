import { describe, expect, it } from 'vitest';
import { readWhen, whenText, writeWhen } from './when';

describe('when it was', () => {
	it.each(['1974', '1974-05', '1974-05-02', ''])(
		'stays what it was after it was read: "%s"',
		(text) => {
			expect(writeWhen(readWhen(text))).toBe(text);
		}
	);

	it('leaves out a day when the month is not known', () => {
		expect(writeWhen({ year: '1974', month: '', day: '3' })).toBe('1974');
		expect(writeWhen({ year: ' ', month: '5', day: '3' })).toBe('');
	});

	it('shows only what is known', () => {
		expect(whenText('1974', 'en-GB')).toBe('1974');
		expect(whenText('1974-05', 'en-GB')).toBe('May 1974');
		expect(whenText('1974-05-02', 'en-GB')).toBe('2 May 1974');
	});
});
