/** The part of a recording that a note is about: "t=1.5,10", or "t=01:30,10:00" in old notes. */
export function partOf(target: string): [number, number] | null {
	// A place in the picture can follow: t=1.5,10&xywh=percent:10,20,5,5 (see spot.ts)
	const time = target.replace(/\s+/g, '').split('&')[0] ?? '';
	if (time.startsWith('xywh=')) return null;
	const clean = time.replace(/^t=/, '');
	const ends = clean.split(',').map((end) => {
		const clock = /^(\d{1,2}):(\d{2})$/.exec(end);
		if (clock) return Number(clock[1]) * 60 + Number(clock[2]);
		return end === '' ? NaN : Number(end);
	});
	const [start, end] = ends;
	if (ends.length !== 2 || start === undefined || end === undefined || isNaN(start) || isNaN(end))
		return null;
	return [start, end];
}

export type TimePart = [start: number, end: number];

/** People write after they heard it: so it starts a little before the touch */
const BEFORE = 5;
const AFTER = 5;

export const partAround = (now: number, length: number | null): TimePart => [
	Math.max(0, now - BEFORE),
	Math.min(length ?? Infinity, now + AFTER)
];

/** Put one end somewhere else. The part stays inside the recording and never turns around. */
export function moveEnd(
	[start, end]: TimePart,
	which: 'start' | 'end',
	to: number,
	length: number | null
): TimePart {
	const at = Math.max(0, Math.min(length ?? Infinity, to));
	return which === 'start' ? [at, Math.max(at, end)] : [Math.min(start, at), at];
}

export const targetText = ([start, end]: TimePart): string =>
	`t=${start.toFixed(1)},${end.toFixed(1)}`;

export const clockText = (seconds: number): string =>
	`${Math.floor(seconds / 60)}:${String(Math.floor(seconds % 60)).padStart(2, '0')}`;

/** What a person typed: "1:05", "1:02:03" or "65". Anything else is null. */
export function secondsIn(text: string): number | null {
	const numbers = text.trim().split(':');
	if (numbers.length > 3 || !numbers.every((n) => /^\d{1,5}$/.test(n))) return null;
	const [first = 0, ...rest] = numbers.map(Number);
	if (rest.some((n) => n > 59)) return null;
	return rest.reduce((sum, n) => sum * 60 + n, first);
}

/** A voice that belongs to a place in the recording */
export interface SpokenAnswer {
	uuid: string;
	media_target: string;
	src: string;
	author: string;
}

/**
 * The answers to hear now, in order: those whose part ended since the last look.
 * A jump is not listening, so what was jumped over stays silent.
 */
export function answersDue(
	answers: SpokenAnswer[],
	before: number,
	now: number,
	ended = false
): SpokenAnswer[] {
	const longestStep = 3;
	if (now - before > longestStep || now < before) return [];
	return answers
		.map((answer) => ({ answer, end: partOf(answer.media_target)?.[1] ?? NaN }))
		.filter(({ end }) => end > before && (end <= now || ended))
		.sort((a, b) => a.end - b.end)
		.map(({ answer }) => answer);
}
