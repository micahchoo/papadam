import type { Licence } from '#lib/api.ts';
import * as m from '#lib/i18n/messages.js';

/** How others may use a recording, in plain words */
export const LICENCES: Record<Licence, () => string> = {
	'': m.licence_unsaid,
	ask: m.licence_ask,
	'by-nc-nd': m.licence_share,
	by: m.licence_use,
	cc0: m.licence_free
};

const COMMONS = 'https://creativecommons.org';
/** The exact legal words; "ask" has none, because it is a request */
export const LEGAL_WORDS: Partial<Record<Licence, string>> = {
	'by-nc-nd': `${COMMONS}/licenses/by-nc-nd/4.0/`,
	by: `${COMMONS}/licenses/by/4.0/`,
	cc0: `${COMMONS}/publicdomain/zero/1.0/`
};
