import type { OwnMap } from '#lib/api.ts';

export type Placed = OwnMap['recordings'][number];
export interface MapSpot {
	x: number;
	y: number;
	recordings: Placed[];
}

/** Dots that would lie on each other become one, which a finger can hit */
export function spotsOf(recordings: Placed[], near = 5): MapSpot[] {
	const spots: MapSpot[] = [];
	for (const r of recordings) {
		if (r.map_x === null || r.map_y === null) continue;
		const { map_x: x, map_y: y } = r;
		const same = spots.find((s) => Math.hypot(s.x - x, s.y - y) < near);
		if (same) same.recordings.push(r);
		else spots.push({ x, y, recordings: [r] });
	}
	return spots;
}

/** The names, in the order of the alphabet; the ones without a name come last */
export function byName(recordings: Placed[]): [string, Placed[]][] {
	const groups = new Map<string, Placed[]>();
	for (const r of recordings) groups.set(r.place, [...(groups.get(r.place) ?? []), r]);
	return [...groups].sort(([a], [b]) => Number(!a) - Number(!b) || a.localeCompare(b));
}
