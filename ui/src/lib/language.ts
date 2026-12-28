/**
 * The language of the screens: what the person chose on this device, else the
 * language of the site, else that of the browser, else English.
 */

import { writable } from 'svelte/store';
import { locales, isLocale, setLocale } from '#lib/i18n/runtime.js';
import type { Locale } from '#lib/i18n/runtime.js';

export const DEVICE_LANGUAGE = 'papadam:language';

/** Each name in its own language, for a person who cannot read the present one */
export const LANGUAGES: Record<Locale, string> = {
	en: 'English',
	hi: 'हिन्दी',
	kn: 'ಕನ್ನಡ',
	ta: 'தமிழ்'
};

/** kn-IN gives kn; an unknown language gives undefined */
function known(tag: string | null | undefined): Locale | undefined {
	const short = tag?.toLowerCase().split('-')[0];
	return isLocale(short) ? short : undefined;
}

function chosen(): Locale | undefined {
	try {
		return known(localStorage.getItem(DEVICE_LANGUAGE));
	} catch {
		return undefined;
	}
}

function ofBrowser(): Locale | undefined {
	if (typeof navigator === 'undefined') return undefined;
	return (navigator.languages ?? []).map(known).find((tag) => tag !== undefined);
}

export const language = writable<Locale>('en');

function use(tag: Locale): void {
	void setLocale(tag, { reload: false });
	if (typeof document !== 'undefined') document.documentElement.lang = tag;
	language.set(tag);
}

/** When the settings of the site arrive. English is what a site has when nobody chose. */
export function siteLanguage(tag: string): void {
	const site = known(tag);
	if (!chosen() && site && site !== 'en') use(site);
}

export function chooseLanguage(tag: Locale): void {
	try {
		localStorage.setItem(DEVICE_LANGUAGE, tag);
	} catch {
		// Then it is for this visit only
	}
	use(tag);
}

/** Every language except English comes from a machine until a speaker has read it */
export const unchecked = (tag: Locale): boolean => tag !== 'en';
export const languages = locales;

use(chosen() ?? ofBrowser() ?? 'en');
