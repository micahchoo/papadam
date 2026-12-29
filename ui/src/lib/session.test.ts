import { beforeEach, describe, expect, it, vi } from 'vitest';
import axios, { AxiosError } from 'axios';
import type { AxiosResponse, InternalAxiosRequestConfig } from 'axios';

const goneTo = vi.fn();
vi.stubGlobal('location', {
	set href(to: string) {
		goneTo(to);
	},
	pathname: '/',
	search: '',
	origin: 'http://test'
});

/** What the server answers for an address; null: no network */
let answers: Record<string, number | null>;
const asked: string[] = [];
axios.defaults.adapter = (config: InternalAxiosRequestConfig) => {
	const url = config.url ?? '';
	asked.push(url);
	const status = answers[url] ?? null;
	if (status === null)
		return Promise.reject(new AxiosError('Network Error', 'ERR_NETWORK', config));
	const response = {
		status,
		data: { access: 'new' },
		config,
		headers: {},
		statusText: ''
	} as AxiosResponse;
	return status < 400
		? Promise.resolve(response)
		: Promise.reject(new AxiosError('no', undefined, config, null, response));
};

const { auth } = await import('#lib/api.ts');

beforeEach(() => {
	goneTo.mockClear();
	asked.length = 0;
	localStorage.setItem('access_token', 'old');
	localStorage.setItem('refresh_token', 'r');
});

describe('the login on a bad network', () => {
	it.each([
		['the network is away', { '/auth/users/me/': null }],
		[
			'the network goes away before the new token',
			{ '/auth/users/me/': 401, '/auth/jwt/refresh/': null }
		],
		['the server restarts', { '/auth/users/me/': 401, '/auth/jwt/refresh/': 502 }]
	])('stays when %s', async (_, given) => {
		answers = given;
		await expect(auth.me()).rejects.toThrow();
		expect(localStorage.getItem('refresh_token')).toBe('r');
		expect(goneTo).not.toHaveBeenCalled();
	});

	it('ends, after one try, when the server refuses the token', async () => {
		answers = { '/auth/users/me/': 401, '/auth/jwt/refresh/': 401 };
		await expect(auth.me()).rejects.toThrow();
		expect(localStorage.getItem('refresh_token')).toBeNull();
		expect(goneTo).toHaveBeenCalledOnce();
		expect(asked).toEqual(['/auth/users/me/', '/auth/jwt/refresh/']);
	});

	it('a wrong password does not load the page again', async () => {
		answers = { '/auth/jwt/create/': 401 };
		await expect(auth.login('a', 'b')).rejects.toThrow();
		expect(goneTo).not.toHaveBeenCalled();
	});
});
