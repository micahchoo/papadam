/** How a person who does not read knows a collection: a colour, a shape and a picture. */

import * as m from '#lib/i18n/messages.js';

export type Shape = 'circle' | 'square' | 'triangle' | 'diamond' | 'hexagon' | 'star';
export interface GroupMark {
	/** The place in COLOURS */
	colour: number;
	shape: Shape;
	/** One emoji, or empty */
	picture: string;
}

/** White is easy to see on each. The server accepts 0 to 7: only add, never reorder. */
export const COLOURS = [
	'#b91c1c',
	'#1d4ed8',
	'#15803d',
	'#7e22ce',
	'#a16207',
	'#0f766e',
	'#be185d',
	'#c2410c'
] as const;

/** Drawn in a square of 100 by 100. The server knows the same names. */
export const SHAPES: Record<Shape, { path: string; name: () => string }> = {
	circle: { path: 'M50 8a42 42 0 1 0 0 84a42 42 0 1 0 0-84z', name: m.mark_circle },
	square: { path: 'M12 12h76v76h-76z', name: m.mark_square },
	triangle: { path: 'M50 4L98 90H2z', name: m.mark_triangle },
	diamond: { path: 'M50 2L98 50L50 98L2 50z', name: m.mark_diamond },
	hexagon: { path: 'M26 8h48l24 42l-24 42h-48l-24-42z', name: m.mark_hexagon },
	star: { path: 'M50 2l15 31l34 5l-25 24l6 34l-30-16l-30 16l6-34l-25-24l34-5z', name: m.mark_star }
};
export const shapes = Object.keys(SHAPES) as Shape[];

/** What a keeper chose; else one from the id, so that it is the same on every page */
export function markOf(group: { id: number; mark?: Partial<GroupMark> }): GroupMark {
	const { colour, shape, picture } = group.mark ?? {};
	return {
		colour: colour !== undefined && colour in COLOURS ? colour : group.id % COLOURS.length,
		shape:
			shape !== undefined && shape in SHAPES
				? shape
				: (shapes[group.id % shapes.length] ?? 'circle'),
		picture: picture ?? ''
	};
}
