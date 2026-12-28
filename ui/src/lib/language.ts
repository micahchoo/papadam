/**
 * The language of the screens: what the person chose on this device, else the
 * language of the site, else that of the browser, else English.
 */

import { writable } from 'svelte/store';
import { availableLanguageTags, isAvailableLanguageTag, setLanguageTag } from '$lib/i18n/runtime';
import type { AvailableLanguageTag } from '$lib/i18n/runtime';

export const DEVICE_LANGUAGE = 'papadam:language';

/** Each name in its own language, for a person who cannot read the present one */
export const LANGUAGES: Record<AvailableLanguageTag, string> = {
	en: 'English',
	hi: 'हिन्दी',
	kn: 'ಕನ್ನಡ',
	ta: 'தமிழ்'
};

/** kn-IN gives kn; an unknown language gives undefined */
function known(tag: string | null | undefined): AvailableLanguageTag | undefined {
	const short = tag?.toLowerCase().split('-')[0];
	return isAvailableLanguageTag(short) ? short : undefined;
}

function chosen(): AvailableLanguageTag | undefined {
	try {
		return known(localStorage.getItem(DEVICE_LANGUAGE));
	} catch {
		return undefined;
	}
}

function ofBrowser(): AvailableLanguageTag | undefined {
	if (typeof navigator === 'undefined') return undefined;
	return (navigator.languages ?? []).map(known).find((tag) => tag !== undefined);
}

export const language = writable<AvailableLanguageTag>('en');

function use(tag: AvailableLanguageTag): void {
	setLanguageTag(tag);
	if (typeof document !== 'undefined') document.documentElement.lang = tag;
	language.set(tag);
}

/** When the settings of the site arrive. English is what a site has when nobody chose. */
export function siteLanguage(tag: string): void {
	const site = known(tag);
	if (!chosen() && site && site !== 'en') use(site);
}

export function chooseLanguage(tag: AvailableLanguageTag): void {
	try {
		localStorage.setItem(DEVICE_LANGUAGE, tag);
	} catch {
		// Then it is for this visit only
	}
	use(tag);
}

/** Every language except English comes from a machine until a speaker has read it */
export const unchecked = (tag: AvailableLanguageTag): boolean => tag !== 'en';
export const languages = availableLanguageTags;

use(chosen() ?? ofBrowser() ?? 'en');
