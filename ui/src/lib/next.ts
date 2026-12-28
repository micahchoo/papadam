import { resolve } from '$app/paths';

/** Where to go after log in: back to what the person wanted, on this site only. */

export function nextPage(
	url: { searchParams: Pick<URLSearchParams, 'get'> },
	otherwise: string = resolve('groups')
): string {
	const next = url.searchParams.get('next') ?? '';
	// "//host" and "/\host" lead to another site
	return /^\/(?![/\\])/.test(next) ? next : otherwise;
}

export const withNext = (page: string, next: string): string =>
	`${page}?next=${encodeURIComponent(next)}`;
