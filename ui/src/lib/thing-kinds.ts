import type { ThingKind } from '#lib/api.ts';
import * as m from '#lib/i18n/messages.js';

/** What each kind of thing is called, and what a person is asked about it */
export const THING_KINDS: Record<
	ThingKind,
	{ one: () => string; many: () => string; text: () => string; voice: () => string; sign: string }
> = {
	word: {
		one: m.thing_word,
		many: m.thing_words,
		text: m.thing_meaning,
		voice: m.thing_say_word,
		sign: '“ ”'
	},
	object: {
		one: m.thing_object,
		many: m.thing_objects,
		text: m.thing_about,
		voice: m.thing_say_about,
		sign: '◆'
	},
	recipe: {
		one: m.thing_recipe,
		many: m.thing_recipes,
		text: m.thing_needs,
		voice: m.thing_say_about,
		sign: '♨'
	}
};
