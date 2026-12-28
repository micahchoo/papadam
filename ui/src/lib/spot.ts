import { partOf } from '#lib/note-time.ts';

/** A place in a picture, in percent of its width and height */
export interface Spot {
	x: number;
	y: number;
	w: number;
	h: number;
}

/** The standard way to write it: "xywh=percent:10,20,5,5", after the time if there is one */
export function spotOf(target: string): Spot | null {
	const found = /(?:^|&)xywh=percent:([\d.]+),([\d.]+),([\d.]+),([\d.]+)$/.exec(target);
	if (!found) return null;
	const [x = NaN, y = NaN, w = NaN, h = NaN] = found.slice(1).map(Number);
	const good = x >= 0 && y >= 0 && w > 0 && h > 0 && x + w <= 100.5 && y + h <= 100.5;
	return good ? { x, y, w, h } : null;
}

const short = (n: number): number => Math.round(n * 10) / 10;

export function targetOf(spot: Spot | null, part: [number, number] | null): string {
	const time = part ? `t=${short(part[0])},${short(part[1])}` : '';
	const place = spot ? `xywh=percent:${[spot.x, spot.y, spot.w, spot.h].map(short).join(',')}` : '';
	return [time, place].filter(Boolean).join('&');
}

/** A touch marks a circle as wide as a face in a group photo */
const TOUCH = 12;
/** A finger that moves less than this did not mean to draw */
const STILL = 3;

/** From where the finger went down to where it went up. "shape" is width / height of the picture. */
export function spotBetween(
	from: { x: number; y: number },
	to: { x: number; y: number },
	shape = 1
): Spot {
	const inside = (n: number) => Math.min(100, Math.max(0, n));
	const a = { x: inside(from.x), y: inside(from.y) };
	const b = { x: inside(to.x), y: inside(to.y) };
	if (Math.abs(a.x - b.x) < STILL && Math.abs(a.y - b.y) < STILL) {
		// Round on the screen, also in a wide picture
		const [w, h] = shape > 1 ? [TOUCH, TOUCH * shape] : [TOUCH / shape, TOUCH];
		const [width, height] = [Math.min(w, 60), Math.min(h, 60)];
		return {
			x: Math.min(100 - width, Math.max(0, a.x - width / 2)),
			y: Math.min(100 - height, Math.max(0, a.y - height / 2)),
			w: width,
			h: height
		};
	}
	return {
		x: Math.min(a.x, b.x),
		y: Math.min(a.y, b.y),
		w: Math.max(STILL, Math.abs(a.x - b.x)),
		h: Math.max(STILL, Math.abs(a.y - b.y))
	};
}

/** In a video a place shows only at its time; a picture has no time */
export function showsAt(target: string, seconds: number): boolean {
	const part = partOf(target);
	return !part || (seconds >= part[0] - 0.2 && seconds <= part[1]);
}
