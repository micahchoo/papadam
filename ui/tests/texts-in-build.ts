/**
 * After `vite build`: no script may hold the texts of the whole app, else every
 * page loads the words of all the others. Run: node tests/texts-in-build.ts
 */
import { globSync, readFileSync } from 'node:fs';

/** The texts that more than one page uses are together about 1 in 3 */
const MOST = 1 / 2;

type Texts = Record<string, unknown>;
const read = (path: string): string => readFileSync(new URL(`../${path}`, import.meta.url), 'utf8');
const hindi = JSON.parse(read('messages/hi.json')) as Texts;
const tamil = JSON.parse(read('messages/ta.json')) as Texts;
const plain = (text: unknown): text is string =>
	typeof text === 'string' && /^[^{}'"`\\\n]+$/.test(text);

// Each text in two languages: the page where people correct a language loads that
// one whole, and may. Not English: its words are also names in the code.
const texts = Object.keys(hindi)
	.map((key) => [hindi[key], tamil[key]])
	.filter((pair) => pair.every(plain) && pair[0] !== pair[1]) as string[][];

const shares = globSync('build/_app/immutable/**/*.js', {
	cwd: new URL('..', import.meta.url)
}).map((path) => {
	const code = read(path);
	const held = texts.filter((pair) => pair.every((text) => code.includes(text)));
	return { path, share: held.length / texts.length };
});

const most = shares.reduce((a, b) => (b.share > a.share ? b : a), { path: '', share: 0 });
if (most.share === 0) throw new Error('No texts in build/. Run `npx vite build` first.');
const found = `${most.path} holds ${Math.round(most.share * 100)}% of all texts`;
if (most.share > MOST) throw new Error(`${found}: every page that needs one loads them all.`);
console.log(found);
