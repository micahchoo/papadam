/** The saved files of a browser, which jsdom does not have. of() shows what is in one cache. */
export function fakeCaches() {
	const all = new Map<string, Map<string, Response>>();
	const of = (name: string): Map<string, Response> => {
		const found = all.get(name) ?? new Map<string, Response>();
		all.set(name, found);
		return found;
	};
	// By the name that was given, or by the full address, as keys() gives it
	const nameIn = (files: Map<string, Response>, request: RequestInfo): string => {
		const name = typeof request === 'string' ? request : request.url;
		const full = (n: string): string => new URL(n, location.href).href;
		return [...files.keys()].find((n) => n === name || full(n) === full(name)) ?? name;
	};
	const find = (files: Map<string, Response>, request: RequestInfo) =>
		files.get(nameIn(files, request))?.clone();
	const open = (name: string) => {
		const files = of(name);
		return Promise.resolve({
			match: (key: RequestInfo) => Promise.resolve(find(files, key)),
			put: (key: RequestInfo, file: Response) =>
				Promise.resolve(void files.set(nameIn(files, key), file)),
			delete: (key: RequestInfo) => Promise.resolve(files.delete(nameIn(files, key))),
			add: async (key: string) => void files.set(key, await fetch(key)),
			keys: () =>
				Promise.resolve([...files.keys()].map((k) => new Request(new URL(k, location.href))))
		});
	};
	const match = (key: RequestInfo, options?: { cacheName?: string }) => {
		const places = options?.cacheName ? [of(options.cacheName)] : [...all.values()];
		return Promise.resolve(places.map((p) => find(p, key)).find(Boolean));
	};
	const erase = (name: string) => {
		const had = of(name).size > 0;
		of(name).clear();
		return Promise.resolve(had);
	};
	const has = (name: string) => Promise.resolve(of(name).size > 0);
	return { of, has, open, match, delete: erase };
}
