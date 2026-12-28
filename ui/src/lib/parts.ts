import * as m from '#lib/i18n/messages.js';

/** The parts of a page. docs/architecture/places.md holds the limits, parts.test.ts holds them true. */
export interface Part {
	id: string;
	name: string;
}

/** An empty part is only for who may put something in it. Look after is no part: it is a page
    of tools behind a button, like More at a recording. */
export const partsOfCollection = (has: {
	things: number;
	toDo: number;
	mayAdd: boolean;
}): Part[] => [
	{ id: 'listen', name: m.part_listen() },
	...(has.things || has.mayAdd ? [{ id: 'things', name: m.part_things() }] : []),
	...(has.toDo || has.mayAdd ? [{ id: 'to-do', name: m.part_to_do() }] : [])
];

export const partsOfRecording = (what: { plays: boolean }): Part[] => [
	{ id: 'notes', name: m.list_notes() },
	...(what.plays ? [{ id: 'words', name: m.part_words() }] : []),
	{ id: 'about', name: m.part_about() }
];

/** What the address asks for, or the first part when this person has no such part */
export const partIn = (parts: Part[], wanted: string | null): string =>
	(parts.find((p) => p.id === wanted) ?? parts[0])?.id ?? '';
