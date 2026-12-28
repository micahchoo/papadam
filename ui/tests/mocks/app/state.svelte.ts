/** Stand-in for $app/state. A test changes it with Object.assign(page, …). */
interface Page {
	url: URL;
	params: Record<string, string>;
	status: number;
}
export const page = $state<Page>({ url: new URL('http://localhost/'), params: {}, status: 200 });
