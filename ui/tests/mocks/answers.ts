import { tick } from 'svelte';

/** A server whose answers come when the test says so, in any order */
export function answersByHand() {
	const waiting: { give: (answer: { data: unknown }) => void; fail: (why: Error) => void }[] = [];
	const settled = async (): Promise<void> => {
		await new Promise((done) => setTimeout(done));
		await tick();
	};
	return {
		ask: () => new Promise((give, fail) => waiting.push({ give, fail })),
		give: (nr: number, data: unknown): Promise<void> => {
			waiting[nr]?.give({ data });
			return settled();
		},
		fail: (nr: number): Promise<void> => {
			waiting[nr]?.fail(new Error('away'));
			return settled();
		}
	};
}
