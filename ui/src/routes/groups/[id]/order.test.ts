import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/svelte';
import axios, { AxiosError } from 'axios';
import type { InternalAxiosRequestConfig } from 'axios';
import { page } from '$app/state';
import * as m from '#lib/i18n/messages.js';
import { KEPT_CACHE } from '#lib/kept-lock.ts';
import { fakeCaches } from '../../../../tests/mocks/caches';

const PAGE = 5;
interface Made {
	uuid: string;
	name: string;
	created_at: string;
}
/** Oldest first; the names go another way than the time */
let archive: Made[];
let asked: string[];
/** Addresses that this phone keeps; null: there is a network */
let offline: Set<string> | null;
let hold: Promise<void> | undefined;

const add = (): void => {
	const nr = archive.length + 1;
	archive.push({
		uuid: `r${nr}`,
		name: `Song ${String((nr * 7) % 100).padStart(2, '0')}`,
		created_at: new Date(Date.UTC(2026, 0, nr)).toISOString()
	});
};

axios.defaults.adapter = async (config: InternalAxiosRequestConfig) => {
	const url = new URL(axios.getUri(config), 'http://x');
	const answer = (data: unknown) => ({ data, status: 200, statusText: '', headers: {}, config });
	const list = url.pathname === '/api/v1/archive/';
	if (list) asked.push(url.search);
	await hold;
	if (list && offline && !offline.has(url.search))
		throw new AxiosError('Network Error', 'ERR_NETWORK', config);
	if (url.pathname === '/api/v1/group/3/') return answer({ id: 3, name: 'Songs', users: [] });
	if (!list) throw new Error(`no ${url.pathname}`);
	const from = (Number(url.searchParams.get('page') ?? 1) - 1) * PAGE;
	const all = url.searchParams.get('order') === 'newest' ? [...archive].reverse() : archive;
	return answer({
		results: all
			.slice(from, from + PAGE)
			.map((r) => ({ ...r, tags: [], group: { id: 3 }, file_extension: 'audio/mpeg' })),
		next: from + PAGE < all.length ? 'more' : null
	});
};
vi.stubGlobal('fetch', () => Promise.resolve(new Response('{}')));
const phone = fakeCaches();
vi.stubGlobal('caches', phone);
vi.mock('#lib/outbox.ts', async (original) => ({
	...(await original<object>()),
	personHere: () => Promise.resolve('1')
}));
const kept = phone.of(KEPT_CACHE);

// Only now: api.ts takes the server from above when it loads
const { default: Collection } = await import('./+page.svelte');

const shown = () =>
	screen.queryAllByRole('link', { name: /^Song/ }).map((a) => a.textContent.trim());
const names = (list: Made[]) => list.map((r) => r.name);
const newest = () => names(archive).reverse();
const more = async () => {
	const before = shown().length;
	await fireEvent.click(screen.getByRole('button', { name: m.search_more() }));
	await waitFor(() => expect(shown().length).toBeGreaterThan(before));
};
const everything = async () => {
	while (screen.queryByRole('button', { name: m.search_more() })) await more();
};
const choose = (value: string) =>
	fireEvent.change(screen.getByLabelText(m.list_order()), { target: { value } });
const open = async () => {
	render(Collection);
	await waitFor(() => expect(shown()).not.toEqual([]));
};

beforeEach(() => {
	archive = [];
	for (let i = 0; i < PAGE * 3 + 2; i++) add();
	asked = [];
	offline = null;
	hold = undefined;
	kept.clear();
	Object.assign(page, { params: { id: '3' } });
});

describe('a collection with more recordings than one page', () => {
	it('begins with the newest of the whole collection', async () => {
		await open();
		expect(shown()).toEqual(newest().slice(0, PAGE));
	});

	it('shows the oldest of the whole collection to who chooses that', async () => {
		await open();
		await choose('oldest');
		await waitFor(() => expect(shown()).toEqual(names(archive).slice(0, PAGE)));
	});

	it('repeats and skips nothing with "more", also after a change of the order', async () => {
		await open();
		await more();
		await choose('oldest');
		await waitFor(() => expect(shown()).toHaveLength(PAGE));
		await everything();
		expect(shown()).toEqual(names(archive));
	});

	it('repeats and skips nothing when somebody adds a recording meanwhile', async () => {
		await open();
		const before = newest();
		add();
		await everything();
		expect(shown()).toEqual(before);
	});

	it('forgets the answer to an order that is not chosen any more', async () => {
		await open();
		let go = (): void => undefined;
		hold = new Promise((done) => (go = done));
		await fireEvent.click(screen.getByRole('button', { name: m.search_more() }));
		await choose('oldest');
		go();
		await waitFor(() => expect(shown()).toEqual(names(archive).slice(0, PAGE)));
	});

	it('asks the server nothing for another order when all recordings are here', async () => {
		await open();
		await everything();
		const before = asked.length;
		await choose('oldest');
		expect(shown()).toEqual(names(archive));
		await choose('ascending');
		expect(shown()).toEqual(names(archive).sort());
		expect(asked).toHaveLength(before);
	});

	it('tries the new order again when the network went away', async () => {
		await open();
		offline = new Set();
		await choose('oldest');
		const again = await screen.findByRole('button', { name: m.collections_load_more_error() });
		offline = null;
		await fireEvent.click(again);
		await waitFor(() => expect(shown()).toEqual(names(archive).slice(0, PAGE)));
	});
});

describe('without a network', () => {
	/** What keep.ts saved: the pages of the list, the oldest first */
	const keep = () => {
		const list = '?searchFrom=selected_collections&searchCollections=3';
		offline = new Set([list, ...[2, 3, 4].map((nr) => `${list}&page=${nr}`)]);
		kept.set('/kept/owner', new Response('1'));
		kept.set('/kept/collection/3', new Response(JSON.stringify({ complete: true, entries: [] })));
	};

	it('shows a kept collection with the newest first, and in the other order', async () => {
		keep();
		await open();
		expect(shown()).toEqual(newest());
		await choose('oldest');
		expect(shown()).toEqual(names(archive));
	});

	it('goes on with a kept collection when the network ends between two pages', async () => {
		await open();
		keep();
		await more();
		expect(shown()).toEqual(newest());
	});

	it('says so when the collection is not kept, and does not ask for every page', async () => {
		offline = new Set();
		render(Collection);
		expect(await screen.findByText(m.collection_failed())).toBeInTheDocument();
		expect(asked).toHaveLength(1);
	});
});
