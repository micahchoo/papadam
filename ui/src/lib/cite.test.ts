import { describe, expect, it } from 'vitest';
import { bibtex, citeLine } from './cite.ts';
import type { Cited } from './cite.ts';

const song: Cited = {
	uuid: '12345678-0000-4000-8000-000000000000',
	name: 'Rain song',
	speaker: 'Asha',
	happened: '1974-08',
	created_at: '2026-03-01T10:00:00Z',
	collection: 'Songs of Hampi',
	site: 'papadam',
	address: 'https://songs.example/groups/1/media/1234_5'
};

describe('how to cite a recording', () => {
	it('names the speaker, the recording, its own year, the place and the address', () => {
		expect(citeLine(song, 'opened today')).toBe(
			`Asha. “Rain song”. 1974. Songs of Hampi, papadam. ${song.address} (opened today)`
		);
	});

	it('leaves out a speaker that nobody named, and takes the year of the upload', () => {
		const line = citeLine({ ...song, speaker: '', happened: '' }, 'x');
		expect(line.startsWith('“Rain song”. 2026.')).toBe(true);
		expect(bibtex({ ...song, speaker: '' }, '2026-12-27')).not.toContain('author');
	});

	it('survives a name that would break a LaTeX file, and keeps the address as it is', () => {
		const entry = bibtex({ ...song, name: 'Rice } & \\input{x} 50% #1' }, '2026-12-27');
		expect(entry).toContain('title = {{Rice \\& input x 50\\% \\#1}}');
		expect(entry).toContain(`url = {${song.address}}`);
		expect(entry.split('{').length).toBe(entry.split('}').length);
	});
});
