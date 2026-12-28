/** How a paper or a book names a recording */
export interface Cited {
	uuid: string;
	name: string;
	speaker: string;
	/** "1974", "1974-05" or "1974-05-12"; empty when nobody knows */
	happened: string;
	created_at: string;
	collection: string;
	site: string;
	address: string;
}

const year = (c: Cited): string => (c.happened || c.created_at).slice(0, 4);

export function citeLine(c: Cited, opened: string): string {
	const parts = [c.speaker, `“${c.name}”`, year(c), `${c.collection}, ${c.site}`];
	return `${parts
		.filter(Boolean)
		.map((p) => p.trim().replace(/\.$/, ''))
		.join('. ')}. ${c.address} (${opened})`;
}

/** The signs that mean something to LaTeX, as plain signs. An address stays as it is. */
const plain = (text: string): string =>
	text
		.replace(/[\\{}]/g, ' ')
		.replace(/[&%$#_]/g, '\\$&')
		.replace(/\s+/g, ' ')
		.trim();

export function bibtex(c: Cited, today: string): string {
	const fields = [
		// Double braces: a name in India is not "first name, last name"
		...(c.speaker ? [`author = {{${plain(c.speaker)}}}`] : []),
		`title = {{${plain(c.name)}}}`,
		`year = {${year(c)}}`,
		`howpublished = {${plain(`${c.collection}, ${c.site}`)}}`,
		`url = {${c.address}}`,
		`urldate = {${today}}`
	];
	return `@misc{recording-${c.uuid.slice(0, 8)}, ${fields.join(', ')}}`;
}
