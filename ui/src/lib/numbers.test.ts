import { afterEach, describe, expect, it, vi } from 'vitest';
import { askNumbers, byNeed, numbersAddress, numbersPage } from './numbers.ts';
import type { ArchiveNumbers } from './numbers.ts';

const numbers = (more: Partial<ArchiveNumbers> = {}): ArchiveNumbers => ({
	name: 'River',
	collections: 1,
	recordings: 5,
	notes: 0,
	new_recordings: 1,
	new_notes: 0,
	people: 1,
	newest: '2026-12-01',
	bad: [],
	...more
});

afterEach(() => vi.unstubAllGlobals());

describe('the link with the numbers', () => {
	it.each([
		['https://a.example/', ''],
		['https://a.example/', 'https://a.example'],
		['https://a.example/papadam/', 'https://api.example:8000']
	])('leads back to the server: %s %s', (site, server) => {
		const page = numbersPage(site, 'to-ken_1', server);
		expect(page.startsWith(`${site}numbers/to-ken_1`)).toBe(true);
		const origin = server === '' ? 'https://a.example' : server;
		expect(numbersAddress(page)).toBe(`${origin}/api/v1/numbers/to-ken_1/`);
	});

	it.each(['', 'river', 'https://a.example/', 'https://a.example/numbers/', 'ftp://a/numbers/x'])(
		'is not "%s"',
		(link) => expect(numbersAddress(link)).toBeNull()
	);

	it('never leads to a program in the page', () => {
		expect(numbersAddress('https://a.example/numbers/x?api=javascript:alert(1)')).toBeNull();
	});
});

describe('asking an archive', () => {
	const link = 'https://a.example/numbers/x';

	it('sends no login along', async () => {
		const fetch = vi.fn().mockResolvedValue(Response.json(numbers()));
		vi.stubGlobal('fetch', fetch);
		expect(await askNumbers(link)).toEqual(numbers());
		expect(fetch.mock.calls[0]?.[1]).toMatchObject({ credentials: 'omit' });
	});

	it.each([
		['a stopped link', () => Promise.resolve(new Response('', { status: 404 }))],
		['no network', () => Promise.reject(new TypeError())],
		['another page', () => Promise.resolve(new Response('<html>'))],
		['other data', () => Promise.resolve(Response.json({ recordings: 'many' }))]
	])('is null after %s', async (_, answer) => {
		vi.stubGlobal('fetch', vi.fn(answer));
		expect(await askNumbers(link)).toBeNull();
	});
});

it('shows first who needs help, then who has been silent for long', () => {
	const all = [
		{ id: 1, link: '', numbers: numbers({ newest: '2026-12-01' }) },
		{ id: 2, link: '', numbers: numbers({ newest: '2025-01-01' }) },
		{ id: 3, link: '', numbers: numbers({ bad: ['backup'] }) },
		{ id: 4, link: '', numbers: null },
		{ id: 5, link: '', numbers: numbers({ newest: null }) }
	];
	expect(byNeed(all).map(({ id }) => id)).toEqual([4, 3, 5, 2, 1]);
});
