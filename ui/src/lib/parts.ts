import * as m from '#lib/i18n/messages.js';

/** The parts of a page. docs/architecture/places.md holds the limits, parts.test.ts holds them true. */
export interface Part {
	id: string;
	name: string;
}

export const partsOfCollection = (who: { member: boolean; keeper: boolean }): Part[] => [
	{ id: 'listen', name: m.part_listen() },
	...(who.member || who.keeper ? [{ id: 'care', name: m.part_care() }] : [])
];

export const partsOfRecording = (what: { plays: boolean }): Part[] => [
	{ id: 'notes', name: m.list_notes() },
	...(what.plays ? [{ id: 'words', name: m.part_words() }] : []),
	{ id: 'about', name: m.part_about() }
];

/** What the address asks for, or the first part when this person has no such part */
export const partIn = (parts: Part[], wanted: string | null): string =>
	(parts.find((p) => p.id === wanted) ?? parts[0])?.id ?? '';
