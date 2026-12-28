/** Stand-in for $app/paths at the root of a site */
export const resolve = (path: string): string => `/${path.replace(/^\//, '')}`;
export const asset = resolve;
