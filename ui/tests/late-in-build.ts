/**
 * After `vite build`: the player and the language files must have the names that the
 * service worker leaves out, else every visitor gets them in advance again.
 * Run: node tests/late-in-build.ts
 */
import { globSync, readFileSync } from 'node:fs';
import { isLate } from '../src/lib/late-scripts.ts';

const root = new URL('..', import.meta.url);
const read = (path: string): string => readFileSync(new URL(path, root), 'utf8');
const scripts = globSync('build/_app/immutable/**/*.js', { cwd: root }).map((path) => ({
	path,
	code: read(path)
}));

// Found by what is in them, not by name. A page holds single texts, never a whole file.
const players = scripts.filter(({ code }) => code.includes('hlsManifestParsed'));
const languages = globSync('messages/*.json', { cwd: root }).map((file) => {
	const keys = Object.keys(JSON.parse(read(file)) as object).filter((key) => !key.startsWith('$'));
	const texts = Object.values(JSON.parse(read(file)) as Record<string, string>).filter((text) =>
		/^[^{}'"`\\\n]{12,}$/.test(text)
	);
	return scripts.filter(
		({ code }) =>
			keys.every((key) => code.includes(key)) && texts.every((text) => code.includes(text))
	);
});

for (const found of [players, ...languages])
	if (found.length !== 1)
		throw new Error(`A late script is in ${found.length} files of build/, not in one of its own.`);
const early = [...players, ...languages.flat()].filter(({ path }) => !isLate(path));
if (early.length > 0)
	throw new Error(`Every visitor gets these in advance: ${early.map((s) => s.path).join(', ')}`);
// The other way round: nothing that a page needs at its start may be left out
const late = scripts.filter(({ path }) => isLate(path));
if (late.length !== players.length + languages.flat().length)
	throw new Error(`Left out by its name only: ${late.map((s) => s.path).join(', ')}`);
console.log(`Not in advance: ${late.map((s) => s.path).join(', ')}`);
