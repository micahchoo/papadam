import { describe, expect, it, vi } from 'vitest';

vi.mock('$app/paths', () => ({ resolve: (path: string) => `/archive/${path}` }));
import { cardAddress, secretIn } from './card';

describe('a card', () => {
	const secret = 'A-long_secret-word-1234567890';

	it('gives back its secret, and no server sees it', () => {
		const address = new URL(cardAddress(secret));
		expect(secretIn(address.href)).toBe(secret);
		expect(address.hash).toContain(secret);
		expect(address.pathname + address.search).not.toContain(secret);
	});

	it.each([
		'',
		'https://other.org/',
		'https://x.org/join/abc',
		'https://x.org/auth/card#',
		'https://x.org/auth/card#short',
		`https://x.org/auth/card#${'a'.repeat(30)}/../x`
	])('is not in "%s"', (text) => {
		expect(secretIn(text)).toBeNull();
	});
});
