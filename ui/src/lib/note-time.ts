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
