/** Tags that are probably one word: another ending, a space, a letter that slipped. */

const plain = (word: string): string =>
	word
		.normalize('NFC')
		.toLowerCase()
		.replace(/[\s\-_.]+/g, '');

/** Is one the other with a single letter added, left out or changed? */
function oneLetter(a: string, b: string): boolean {
	const [short, long] = a.length <= b.length ? [[...a], [...b]] : [[...b], [...a]];
	if (long.length - short.length > 1) return false;
	const at = short.findIndex((c, i) => c !== long[i]);
	if (at < 0) return true;
	return (
		long.slice(at + 1).join('') ===
		short.slice(at + (short.length === long.length ? 1 : 0)).join('')
	);
}

function same(a: string, b: string): boolean {
	if (a === b) return true;
	const [short, long] = a.length <= b.length ? [a, b] : [b, a];
	if (short.length > 2 && (long === `${short}s` || long === `${short}es`)) return true;
	// In a short word one letter makes another word: "rain" and "ruin"
	return [...short].length > 5 && !/\d/.test(long) && oneLetter(a, b);
}

export function alike<T extends { name: string }>(tags: T[]): T[][] {
	const groups: T[][] = [];
	for (const tag of tags) {
		const known = groups.find((g) => g.some((t) => same(plain(t.name), plain(tag.name))));
		if (known) known.push(tag);
		else groups.push([tag]);
	}
	return groups.filter((g) => g.length > 1);
}
