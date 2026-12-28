import { describe, expect, it } from 'vitest';
import { nextPage, withNext } from './next';

const after = (address: string) => nextPage(new URL(address, 'https://papad.test'));

describe('where to go after log in', () => {
	it('goes back to the page that asked for it', () => {
		expect(after(withNext('/auth/login', '/join/a_b-c?x=1&y=2'))).toBe('/join/a_b-c?x=1&y=2');
	});

	it.each(['https://evil.test', '//evil.test', '/\\evil.test', 'javascript:alert(1)', ''])(
		'never leaves the site: %s',
		(next) => {
			expect(after(withNext('/auth/login', next))).toBe('/groups');
		}
	);
});
