import { describe, expect, it } from 'vitest';
import { answersDue, partOf } from './note-time';

const answer = (uuid: string, media_target: string) => ({
	uuid,
	media_target,
	src: `${uuid}.mp3`,
	author: ''
});
const due = (...args: Parameters<typeof answersDue>) => answersDue(...args).map((a) => a.uuid);

describe('partOf', () => {
	it('reads seconds and the clock of old notes', () => {
		expect(partOf('t=1.5,10')).toEqual([1.5, 10]);
		expect(partOf('t=01:30, 10:00')).toEqual([90, 600]);
	});

	it.each(['', 't=', 't=5', 't=,', 't=a,b', 't=1,2,3'])('gives nothing for %j', (target) => {
		expect(partOf(target)).toBeNull();
	});
});

describe('answersDue', () => {
	const answers = [answer('late', 't=0,12'), answer('early', 't=0,11'), answer('broken', 'soon')];

	it('gives each answer once, when the part it is about has ended', () => {
		expect(due(answers, 10, 10.5)).toEqual([]);
		expect(due(answers, 10.8, 11)).toEqual(['early']);
		expect(due(answers, 11, 11.3)).toEqual([]);
	});

	it('gives two that end together in the order of the recording', () => {
		expect(due(answers, 10.9, 12.1)).toEqual(['early', 'late']);
	});

	it('stays silent when the person jumps over a part, or back', () => {
		expect(due(answers, 2, 300)).toEqual([]);
		expect(due(answers, 300, 11.5)).toEqual([]);
	});

	it('gives at the end what reaches beyond the end', () => {
		expect(due([answer('last', 't=50,61')], 59.8, 60, true)).toEqual(['last']);
	});
});
