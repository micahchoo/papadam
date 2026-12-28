/** The sentences of the screens in each language, for the page that corrects them. */

const FILES = import.meta.glob<{ default: Record<string, string> }>('/messages/*.json');

/** Empty for a language that has no file yet */
export async function sentencesOf(language: string): Promise<Record<string, string>> {
	const file = await FILES[`/messages/${language}.json`]?.();
	return Object.fromEntries(
		Object.entries(file?.default ?? {}).filter(([key]) => !key.startsWith('$'))
	);
}

/** "Hear {name}" gives ["{name}"] */
export const blanksIn = (text: string): string[] => [
	...new Set([...text.matchAll(/\{[^{}]*\}/g)].map(([blank]) => blank))
];

export function keepsBlanks(english: string, text: string): boolean {
	const [wanted, found] = [blanksIn(english).sort(), blanksIn(text).sort()];
	return wanted.join() === found.join();
}

/** What messages/<language>.json becomes. English keeps the order, and nothing else is in it. */
export function fileOf(
	english: Record<string, string>,
	today: Record<string, string>,
	own: Record<string, string>
): string {
	const rows = Object.keys(english).flatMap((key) => {
		const text = own[key] ?? today[key];
		return text === undefined ? [] : [[key, text]];
	});
	return `${JSON.stringify(Object.fromEntries(rows), null, '\t')}\n`;
}
