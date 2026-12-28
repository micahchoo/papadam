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

	it('stays quiet when the server does not answer', async () => {
		getNews.mockRejectedValue(new Error('offline'));
		const { countNews, waiting } = await fresh();
		await expect(countNews(0)).resolves.toBeUndefined();
		expect(get(waiting)).toBe(0);
	});
});
