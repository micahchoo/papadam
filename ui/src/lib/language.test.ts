import { beforeEach, describe, expect, it, vi } from 'vitest';
import { get } from 'svelte/store';

async function visit(browser: string[]) {
	vi.resetModules();
	vi.spyOn(navigator, 'languages', 'get').mockReturnValue(browser);
	const made = await import('./language');
	return { ...made, now: () => get(made.language) };
}

beforeEach(() => localStorage.clear());

describe('the language of the screens', () => {
	it('follows the browser, then the site, then the person', async () => {
		const page = await visit(['fr-FR', 'ta-IN', 'en']);
		expect(page.now()).toBe('ta');
		page.siteLanguage('kn');
		expect(page.now()).toBe('kn');
		page.chooseLanguage('en');
		page.siteLanguage('kn');
		expect(page.now()).toBe('en');
		expect((await visit(['hi'])).now()).toBe('en');
	});

	it.each(['', 'xx', '../kn', 'en'])(
		'a site with the language "%s" changes nothing',
		async (tag) => {
			const page = await visit(['hi']);
			page.siteLanguage(tag);
			expect(page.now()).toBe('hi');
		}
	);

	it('every translation has the same places for names and numbers as English', async () => {
		const read = async (tag: string) =>
			(await import(`../../messages/${tag}.json`)).default as Record<string, string>;
		const places = (text: string) => (text.match(/\{\w+\}/g) ?? []).sort();
		const english = await read('en');
		for (const tag of ['hi', 'kn', 'ta'])
			for (const [key, text] of Object.entries(await read(tag))) {
				if (key === '$schema') continue;
				expect(english, `${tag} ${key}`).toHaveProperty([key]);
				expect(places(text), `${tag} ${key}`).toEqual(places(english[key] ?? ''));
			}
	});
});
