/** Stand-in for SvelteKit's $app/navigation, which exists only inside the app. */
export const goto = (_url: string, _options?: object): Promise<void> => Promise.resolve();
