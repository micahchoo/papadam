/** The words of a note without its markup */
export const plainWords = (html: string): string =>
	new DOMParser().parseFromString(html, 'text/html').body.textContent ?? '';
