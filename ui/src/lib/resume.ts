/** Remembers, on this device only, where a person stopped in each recording. */

const KEY = 'papadam:stopped-at';
/** Older places are forgotten, so that the list stays small */
const MOST = 200;
/** Too near to the start or the end to be worth a jump */
const EDGE = 15;

type Places = [uuid: string, seconds: number][];

function read(): Places {
	try {
		const stored: unknown = JSON.parse(localStorage.getItem(KEY) ?? '[]');
		return Array.isArray(stored) ? (stored as Places) : [];
	} catch {
		// Storage is blocked or damaged: then there is just nothing to remember
		return [];
	}
}

export function rememberPlace(uuid: string, seconds: number, duration: number): void {
	const others = read().filter(([u]) => u !== uuid);
	const worthIt = seconds > EDGE && seconds < duration - EDGE;
	try {
		localStorage.setItem(
			KEY,
			JSON.stringify(worthIt ? [[uuid, Math.floor(seconds)], ...others].slice(0, MOST) : others)
		);
	} catch {
		// Full or blocked storage must not stop the player
	}
}

/** The recordings that wait for their end, the last one first */
export const waitingToEnd = (most: number): string[] =>
	read()
		.slice(0, most)
		.map(([uuid]) => uuid);

/** Seconds, or null to begin at the start */
export function placeIn(uuid: string, duration: number): number | null {
	const seconds = read().find(([u]) => u === uuid)?.[1];
	return typeof seconds === 'number' && seconds < duration - EDGE ? seconds : null;
}
