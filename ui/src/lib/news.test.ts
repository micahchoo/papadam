import { get } from 'svelte/store';
import { beforeEach, describe, expect, it, vi } from 'vitest';

const { getCount, getPage } = vi.hoisted(() => ({ getCount: vi.fn(), getPage: vi.fn() }));
vi.mock('#lib/api.ts', () => ({ news: { count: getCount, get: getPage } }));

const fresh = async () => {
	vi.resetModules();
	return import('./news');
};
beforeEach(() => {
	vi.clearAllMocks();
	getPage.mockResolvedValue({});
});

describe('the number in the menu', () => {
	it('counts notes, speakers and corrections that wait', async () => {
		getCount.mockResolvedValue({
			data: { new: 2, take_back: 1, asks: 0, guests: [], changes: 1, disk_free: 12 }
		});
		const { countNews, waiting } = await fresh();
		await countNews(0);
		expect(get(waiting)).toBe(5);
	});

	it('does not ask again on every page', async () => {
		getCount.mockResolvedValue({
			data: { new: 0, take_back: 0, asks: 0, guests: [], changes: 0, disk_free: null }
		});
		const { countNews } = await fresh();
		await countNews(0);
		await countNews(59_000);
		expect(getCount).toHaveBeenCalledTimes(1);
		await countNews(61_000);
		expect(getCount).toHaveBeenCalledTimes(2);
	});

	it('keeps what the news page counted, when an older answer comes late', async () => {
		let answer: (news: unknown) => void = () => undefined;
		getCount.mockReturnValue(new Promise((resolve) => (answer = resolve)));
		const { countNews, counted, waiting } = await fresh();
		const older = countNews(0);
		counted(1, 500);
		answer({
			data: { new: 4, take_back: 1, asks: 0, guests: [], changes: 0, disk_free: null }
		});
		await older;
		expect(get(waiting)).toBe(1);
	});

	it('does not ask again just after the news page has counted', async () => {
		const { countNews, counted } = await fresh();
		counted(1, 0);
		await countNews(59_000);
		expect(getCount).not.toHaveBeenCalled();
	});

	it('reads the whole list only when other notes are new, so that it opens without a network', async () => {
		const answer = (n: number) => ({
			data: { new: n, take_back: 1, asks: 0, guests: [], changes: 0, disk_free: null }
		});
		const { countNews } = await fresh();
		const lists: number[] = [];
		for (const [minute, n] of [0, 2, 2, 3, 0].entries()) {
			getCount.mockResolvedValue(answer(n));
			await countNews(minute * 61_000);
			lists.push(getPage.mock.calls.length);
		}
		expect(lists).toEqual([0, 1, 1, 2, 2]);
	});

	it('keeps the number when the whole list does not come', async () => {
		getCount.mockResolvedValue({
			data: { new: 2, take_back: 0, asks: 0, guests: [], changes: 0, disk_free: null }
		});
		getPage.mockRejectedValue(new Error('offline'));
		const { countNews, waiting } = await fresh();
		await countNews(0);
		expect(get(waiting)).toBe(2);
	});

	it('stays quiet when the server does not answer', async () => {
		getCount.mockRejectedValue(new Error('offline'));
		const { countNews, waiting } = await fresh();
		await expect(countNews(0)).resolves.toBeUndefined();
		expect(get(waiting)).toBe(0);
	});
});
