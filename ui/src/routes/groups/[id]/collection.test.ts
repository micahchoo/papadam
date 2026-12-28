import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fakeCaches } from '../../../../tests/mocks/caches';
import { KEPT_CACHE } from '#lib/kept-lock.ts';
import { fireEvent, render, screen, waitFor, within } from '@testing-library/svelte';
import axios from 'axios';
import type { InternalAxiosRequestConfig } from 'axios';
import { page } from '$app/state';
import type { Me } from '#lib/api.ts';
import * as m from '#lib/i18n/messages.js';

const PAGES = 60;
const MEGABYTE = 1_000_000;
let asked: number[] = [];
let broken = false;

/** The server: a collection with many pages of recordings, and nothing else */
axios.defaults.adapter = (config: InternalAxiosRequestConfig) => {
	const answer = (data: unknown) =>
		Promise.resolve({ data, status: 200, statusText: '', headers: {}, config });
	if (config.url === '/api/v1/group/3/') return answer({ id: 3, name: 'Songs', users: [] });
	if (config.url !== '/api/v1/archive/') return Promise.reject(new Error(`no ${config.url}`));
	const nr = Number(axios.getUri(config).match(/[?&]page=(\d+)/)?.[1] ?? 1);
	asked.push(nr);
	if (broken && nr > 1) return Promise.reject(new Error('no network'));
	const recording = { uuid: `r${nr}`, name: `Song ${nr}`, tags: [], group: { id: 3 } };
	return answer({
		results: [
			{ ...recording, orig_size: MEGABYTE, file_extension: 'audio/mpeg', created_at: '2026-01-01' }
		],
		next: nr < PAGES ? 'more' : null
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
const { currentUser } = await import('#lib/stores.ts');
const { default: Collection } = await import('./+page.svelte');

/** What a browser does after a touch or a key on the title. jsdom does not. */
const flip = () => {
	const drawer = screen.getByText(m.drawer_take()).closest('details') as HTMLDetailsElement;
	drawer.open = !drawer.open;
	return fireEvent(drawer, new Event('toggle'));
};
const size = () => screen.findByText(m.keep_size({ size: `${PAGES} MB` }));

describe('a collection with many recordings', () => {
	beforeEach(async () => {
		asked = [];
		broken = false;
		kept.clear();
		Object.assign(page, { params: { id: '3' } });
		currentUser.set({ id: 1, username: 'asha', groups: [] } as unknown as Me);
		render(Collection);
		await screen.findByText(m.drawer_take());
		// What the page wants on its own gets the time to be asked
		await new Promise((r) => setTimeout(r, 100));
	});

	it('opens with one page of the list', () => {
		expect(asked).toEqual([1]);
	});

	it('tells how much it needs when the drawer opens, and does not count again', async () => {
		await flip();
		expect(await size()).toBeVisible();
		const before = asked.length;
		await flip();
		await flip();
		expect(await size()).toBeVisible();
		expect(asked).toHaveLength(before);
	});

	it('counts once when the drawer closes and opens before the answer', async () => {
		await flip();
		await flip();
		await flip();
		await size();
		expect(asked.filter((p) => p === PAGES)).toHaveLength(1);
	});

	it('tries again at the next opening when the network was away', async () => {
		broken = true;
		await flip();
		await waitFor(() => expect(asked).toContain(2));
		const panel = within(screen.getByRole('region', { name: m.keep_button() }));
		await waitFor(() => expect(panel.queryByText(m.activity_loading())).toBeNull());
		broken = false;
		await flip();
		await flip();
		expect(await size()).toBeVisible();
	});

	it('says that it is on this phone without a question to the server', async () => {
		kept.set(
			'/kept/collection/3',
			new Response(
				JSON.stringify({ at: '2026-01-01', bytes: MEGABYTE, complete: true, entries: [] })
			)
		);
		kept.set('/kept/owner', new Response('1'));
		await flip();
		expect(await screen.findByText(m.keep_remove())).toBeVisible();
		expect(asked).toEqual([1]);
	});
});
