import { expect, it } from 'vitest';
import en from '../../messages/en.json';
import hi from '../../messages/hi.json';
import kn from '../../messages/kn.json';
import ta from '../../messages/ta.json';

const blanks = (text: string): string[] => (text.match(/\{\w+\}/g) ?? []).sort();

it.each(Object.entries({ hi, kn, ta }))(
	'has every sentence in %s, with the same blanks to fill',
	(_, words: Record<string, string>) => {
		expect(Object.keys(words).sort()).toEqual(Object.keys(en).sort());
		const wrong = Object.entries(en).filter(
			([key, text]) => blanks(words[key] ?? '').join() !== blanks(text).join()
		);
		expect(wrong.map(([key]) => key)).toEqual([]);
	}
);
