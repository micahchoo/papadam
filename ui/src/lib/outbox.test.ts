import 'fake-indexeddb/auto';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import {
	forgetTokens,
	newId,
	onlyOnWifi,
	putInOutbox,
	saveTokens,
	setOnlyOnWifi,
	sendWaiting,
	throwAway,
	waitingThings,
	WaitsInOutbox
} from './outbox';

const tokenOf = (user: string): string => `x.${btoa(JSON.stringify({ user_id: user }))}.y`;
const server = vi.fn<(url: string | URL, init: RequestInit) => Promise<Response>>();
vi.stubGlobal('fetch', server);
const says = (status: number, body = {}) =>
	Promise.resolve(new Response(JSON.stringify(body), { status }));

async function note(text: string): Promise<void> {
	const form = new FormData();
	form.append('uuid', newId());
	form.append('annotation_text', text);
	await putInOutbox('note', '/api/v1/annotate/', form);
}
const texts = async (): Promise<string[]> => (await waitingThings()).map((w) => w.name);

let clock = 0;
vi.spyOn(Date, 'now').mockImplementation(() => ++clock);

beforeEach(async () => {
	server.mockReset();
	for (const user of ['ann', 'ben']) {
		await saveTokens(tokenOf(user), 'r');
		for (const w of await waitingThings()) await throwAway(w.id);
	}
	await saveTokens(tokenOf('ann'), 'r');
});

describe('the outbox', () => {
	it('sends the oldest first, each with its id, and forgets only what arrived', async () => {
		await note('one');
		await note('two');
		const [first] = await waitingThings();
		server
			.mockImplementationOnce(() => says(201))
			.mockImplementationOnce(() => Promise.reject(new TypeError('no network')));
		await expect(sendWaiting()).rejects.toThrow();
		expect((server.mock.calls[0]?.[1].body as FormData).get('uuid')).toBe(first?.id);
		expect(await texts()).toEqual(['two']);
	});

	it.each([500, 502, 429])('keeps everything when the server answers %i', async (status) => {
		await note('one');
		server.mockImplementation(() => says(status));
		await expect(sendWaiting()).rejects.toThrow();
		expect(await texts()).toEqual(['one']);
		expect((await waitingThings())[0]?.refused).toBeUndefined();
	});

	it('keeps what the server refuses, sends the rest, and asks again only on demand', async () => {
		await note('bad');
		await note('good');
		server.mockImplementation((_, init) =>
			says((init.body as FormData).get('annotation_text') === 'bad' ? 403 : 201)
		);
		await sendWaiting();
		expect(await waitingThings()).toMatchObject([{ name: 'bad', refused: true }]);
		server.mockClear();
		await sendWaiting();
		expect(server).not.toHaveBeenCalled();
		await sendWaiting(true);
		expect(server).toHaveBeenCalledOnce();
	});

	it('gets a new token by itself; without one everything stays', async () => {
		await note('one');
		server.mockImplementation(() => says(401));
		await expect(sendWaiting()).rejects.toThrow();
		expect(await texts()).toEqual(['one']);
		let fresh = false;
		server.mockImplementation((url) => {
			if (String(url).includes('/refresh/')) {
				fresh = true;
				return says(200, { access: tokenOf('ann') });
			}
			return says(fresh ? 201 : 401);
		});
		await sendWaiting();
		expect(await texts()).toEqual([]);
	});

	it('never sends or shows the things of another person on a shared phone', async () => {
		await note('from ann');
		await saveTokens(tokenOf('ben'), 'r');
		await sendWaiting();
		expect(server).not.toHaveBeenCalled();
		expect(await texts()).toEqual([]);
		await saveTokens(tokenOf('ann'), 'r');
		expect(await texts()).toEqual(['from ann']);
	});

	it('two triggers at once send once', async () => {
		await note('one');
		server.mockImplementation(() => says(201));
		await Promise.all([sendWaiting(), sendWaiting()]);
		expect(server).toHaveBeenCalledOnce();
	});
});

describe('without a network', () => {
	it('a new note waits, and what the server refuses does not', async () => {
		vi.stubGlobal('location', { href: 'http://test/', origin: 'http://test' });
		const { default: axios, AxiosError } = await import('axios');
		let status: number | null = null;
		axios.defaults.adapter = (config) =>
			Promise.reject(
				new AxiosError(
					'x',
					undefined,
					config,
					null,
					status === null
						? undefined
						: ({ status, data: {}, config, headers: {}, statusText: '' } as never)
				)
			);
		// Only now: the client copies the settings of axios
		const { annotations } = await import('#lib/api.ts');
		const form = new FormData();
		form.append('annotation_text', 'hello');
		await expect(annotations.create(form)).rejects.toThrow(WaitsInOutbox);
		expect(await texts()).toEqual(['hello']);
		status = 400;
		await expect(annotations.create(new FormData())).rejects.not.toThrow(WaitsInOutbox);
		expect(await texts()).toEqual(['hello']);
	});
});

describe('only on Wi-Fi', () => {
	const network = (type: string | undefined): void => {
		Object.defineProperty(navigator, 'connection', {
			configurable: true,
			value: type === undefined ? undefined : Object.assign(new EventTarget(), { type })
		});
	};
	async function recording(name: string): Promise<void> {
		const form = new FormData();
		form.append('uuid', newId());
		form.append('name', name);
		await putInOutbox('recording', '/api/v1/archive/', form);
	}
	beforeEach(async () => {
		await setOnlyOnWifi(true);
		server.mockImplementation(() => says(201));
		await recording('a song');
		await note('a word');
	});
	afterEach(async () => {
		await setOnlyOnWifi(false);
		network(undefined);
	});

	it('keeps the recordings on mobile data, and sends the notes', async () => {
		network('cellular');
		await sendWaiting();
		expect(await texts()).toEqual(['a song']);
	});

	it('sends all when the person asks', async () => {
		network('cellular');
		await sendWaiting(true);
		expect(await texts()).toEqual([]);
	});

	it.each(['wifi', undefined])('sends all when the network is %s', async (type) => {
		network(type);
		await sendWaiting();
		expect(await texts()).toEqual([]);
	});

	it('stays the choice of the phone when a person logs out', async () => {
		await forgetTokens();
		expect(await onlyOnWifi()).toBe(true);
		expect(await waitingThings()).toEqual([]);
	});
});
