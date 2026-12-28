/** The small script at the top of app.html, on a phone with an old browser. */
import { readFileSync } from 'node:fs';
import { afterEach, expect, it } from 'vitest';

const script = /<script>(.*?)<\/script>/s.exec(readFileSync('src/app.html', 'utf8'))?.[1] ?? '';
const LACKS: [object, string][] = [
	[Object, 'hasOwn'],
	[Array.prototype, 'at'],
	[Array.prototype, 'findLast'],
	[Array.prototype, 'findLastIndex'],
	[AbortSignal, 'timeout']
];
const now = LACKS.map(([on, name]) => Object.getOwnPropertyDescriptor(on, name));
const run = () => window.eval(script) as unknown;

afterEach(() => {
	LACKS.forEach(([on, name], i) => Object.defineProperty(on, name, now[i] ?? {}));
});

it('gives an old browser what the app uses', async () => {
	for (const [on, name] of LACKS) Reflect.deleteProperty(on, name);
	expect('at' in Array.prototype).toBe(false);
	run();
	const list = [1, 2, 3, 2];
	expect([list.at(-1), list.at(0), list.at(9), [].at(-1)]).toEqual([2, 1, undefined, undefined]);
	expect([list.findLastIndex((n) => n === 2), list.findLastIndex((n) => n > 9)]).toEqual([3, -1]);
	expect([list.findLast((n) => n < 3), list.findLast((n) => n > 9)]).toEqual([2, undefined]);
	expect([Object.hasOwn({ a: 1 }, 'a'), Object.hasOwn({}, 'toString')]).toEqual([true, false]);
	expect(Object.keys(list)).toHaveLength(list.length);
	const signal = AbortSignal.timeout(1);
	await new Promise((resolve) => setTimeout(resolve, 20));
	expect(signal.aborted).toBe(true);
});

it('leaves a new browser alone', () => {
	const own = Array.prototype.at;
	run();
	expect(Array.prototype.at).toBe(own);
});
