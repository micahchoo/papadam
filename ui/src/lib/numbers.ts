/** The numbers of an archive, here or on another server; see numbers.py */

export interface ArchiveNumbers {
	name: string;
	collections: number;
	recordings: number;
	notes: number;
	new_recordings: number;
	new_notes: number;
	people: number;
	/** A day, or null when there is no recording */
	newest: string | null;
	/** What does not work, by its name in health.py */
	bad: string[];
}

/** The page with the numbers. It names the server only when that has another address. */
export function numbersPage(site: string, token: string, server: string): string {
	const page = new URL(`numbers/${encodeURIComponent(token)}`, site);
	if (server !== '' && new URL(server, site).origin !== page.origin)
		page.searchParams.set('api', server);
	return page.href;
}

/** Where a program asks for the numbers of that page. Null: it is no such link. */
export function numbersAddress(link: string): string | null {
	let page: URL;
	let server: URL;
	try {
		page = new URL(link.trim());
		server = new URL(page.searchParams.get('api') ?? page.origin);
	} catch {
		return null;
	}
	const token = /\/numbers\/([\w-]+)\/?$/.exec(page.pathname)?.[1];
	if (token === undefined || !/^https?:$/.test(server.protocol)) return null;
	return `${server.origin}/api/v1/numbers/${token}/`;
}

/** Asks the archive itself. It may be slow or gone, so nobody waits for ever. */
export async function askNumbers(link: string): Promise<ArchiveNumbers | null> {
	const address = numbersAddress(link);
	if (address === null) return null;
	try {
		const answer = await fetch(address, {
			credentials: 'omit',
			signal: AbortSignal.timeout(20_000)
		});
		if (!answer.ok) return null;
		const said = (await answer.json()) as Partial<ArchiveNumbers>;
		return typeof said.recordings === 'number' && Array.isArray(said.bad)
			? (said as ArchiveNumbers)
			: null;
	} catch {
		return null;
	}
}

export interface Helped {
	id: number;
	link: string;
	/** undefined: it has not answered yet; null: it does not answer */
	numbers: ArchiveNumbers | null | undefined;
}

/** Who needs help comes first; then who has been silent for the longest time. */
export function byNeed(all: Helped[]): Helped[] {
	const need = ({ numbers }: Helped): number =>
		numbers === null ? 2 : numbers !== undefined && numbers.bad.length > 0 ? 1 : 0;
	const day = ({ numbers }: Helped): string => numbers?.newest ?? '';
	return [...all].sort((a, b) => need(b) - need(a) || day(a).localeCompare(day(b)));
}
