import { get } from 'svelte/store';
import { beforeEach, describe, expect, it, vi } from 'vitest';

const { getNews } = vi.hoisted(() => ({ getNews: vi.fn() }));
vi.mock('#lib/api.ts', () => ({ news: { get: getNews } }));

const fresh = async () => {
	vi.resetModules();
	return import('./news');
};
beforeEach(() => vi.clearAllMocks());

describe('the number in the menu', () => {
	it('counts notes, speakers and corrections that wait', async () => {
		getNews.mockResolvedValue({
			data: { new: 2, take_back: 1, asks: 0, guests: [], changes: 1, disk_free: 12 }
		});
		const { countNews, waiting } = await fresh();
		await countNews(0);
		expect(get(waiting)).toBe(5);
	});

	it('does not ask again on every page', async () => {
		getNews.mockResolvedValue({
			data: { new: 0, take_back: 0, asks: 0, guests: [], changes: 0, disk_free: null }
		});
		const { countNews } = await fresh();
		await countNews(0);
		await countNews(59_000);
		expect(getNews).toHaveBeenCalledTimes(1);
		await countNews(61_000);
		expect(getNews).toHaveBeenCalledTimes(2);
	});

	it('keeps what the news page counted, when an older answer comes late', async () => {
		let answer: (news: unknown) => void = () => undefined;
		getNews.mockReturnValue(new Promise((resolve) => (answer = resolve)));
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
		expect(getNews).not.toHaveBeenCalled();
	});

	it('stays quiet when the server does not answer', async () => {
		getNews.mockRejectedValue(new Error('offline'));
		const { countNews, waiting } = await fresh();
		await expect(countNews(0)).resolves.toBeUndefined();
		expect(get(waiting)).toBe(0);
	});
});
