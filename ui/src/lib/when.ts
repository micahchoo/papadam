/** When a recording was made or its story took place: "1974", "1974-05" or "1974-05-12". */

export interface When {
	year: string;
	/** 1 to 12, or empty */
	month: string;
	day: string;
}

const two = (n: string): string => n.padStart(2, '0');

export function readWhen(text: string): When {
	const [year = '', month = '', day = ''] = text.split('-');
	return { year, month: month && String(Number(month)), day: day && String(Number(day)) };
}

/** As much as is known, from the left: a day without its month says nothing */
export function writeWhen({ year, month, day }: When): string {
	const y = year.trim();
	if (!y || !month) return y;
	return day ? `${y}-${two(month)}-${two(day)}` : `${y}-${two(month)}`;
}

export function whenText(text: string, locale: string): string {
	const { year, month, day } = readWhen(text);
	if (!month) return year;
	const at = new Date(Number(year), Number(month) - 1, Number(day || 1));
	return at.toLocaleDateString(locale, {
		year: 'numeric',
		month: 'long',
		...(day ? { day: 'numeric' } : {})
	});
}

export const monthNames = (locale: string): string[] =>
	Array.from({ length: 12 }, (_, i) =>
		new Date(2000, i, 1).toLocaleDateString(locale, { month: 'long' })
	);
