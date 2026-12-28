// SvelteKit's base is '' at the site root and '/sub' in a folder: never '/'.
export const base = '';
export const assets = '';
export const resolveRoute = (id: string, _params: Record<string, string>): string => `/${id}`;
