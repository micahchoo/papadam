/** Turns the server's daily counts into columns that fit on a screen. */

import type { DailyStat } from '#lib/api.ts';

export type Unit = 'day' | 'week' | 'month' | 'year';

export interface Column {
	/** First day of the column, UTC midnight */
	start: Date;
	total: number;
}

const DAY = 86_400_000;
const midnight = (d: Date): number => Date.UTC(d.getUTCFullYear(), d.getUTCMonth(), d.getUTCDate());

function starts(unit: Unit, first: number, today: number): number[] {
	const list: number[] = [];
	if (unit === 'day' || unit === 'week') {
		const step = unit === 'day' ? DAY : 7 * DAY;
		// Back from today, so that the newest column is always a full one
		for (let t = today + DAY - step; t > first - step; t -= step) list.unshift(t);
		return list;
	}
	const from = new Date(first);
	const months = unit === 'month' ? 1 : 12;
	for (
		let y = from.getUTCFullYear(), n = unit === 'month' ? from.getUTCMonth() : 0;
		;
		n += months
	) {
		const t = Date.UTC(y, n, 1);
		if (t > today) return list;
		list.push(t);
	}
}

/** Every column from the first item until today. Quiet times stay visible as gaps. */
export function columns(rows: DailyStat[], now = new Date()): { unit: Unit; columns: Column[] } {
	const items = rows.map((r) => ({
		at: Date.parse(`${r.created_date}T00:00:00Z`),
		total: r.total
	}));
	if (items.length === 0) return { unit: 'day', columns: [] };
	const first = Math.min(...items.map((i) => i.at));
	const today = Math.max(midnight(now), ...items.map((i) => i.at));
	const days = (today - first) / DAY + 1;
	const unit: Unit =
		days <= 31 ? 'day' : days <= 26 * 7 ? 'week' : days <= 3 * 365 ? 'month' : 'year';
	const list = starts(unit, first, today).map((t) => ({ start: new Date(t), total: 0 }));
	for (const item of items) {
		const column = list.findLast((c) => c.start.getTime() <= item.at);
		if (column) column.total += item.total;
	}
	return { unit, columns: list };
}
