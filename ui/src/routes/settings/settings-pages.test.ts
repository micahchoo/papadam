import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/svelte';

const api = vi.hoisted(() => ({
	secondStep: { isOn: vi.fn(), begin: vi.fn(), turnOn: vi.fn(), turnOff: vi.fn() },
	ownWords: { languages: vi.fn(), of: vi.fn(), save: vi.fn() }
}));
vi.mock('#lib/api.ts', () => ({
	...api,
	fieldError: (e: Record<string, unknown>, field: string) => e[field]
}));
vi.mock('$app/navigation', () => ({ goto: vi.fn() }));
const words = vi.hoisted(() => ({
	en: { hello: 'Hello', hear: 'Hear {name}' } as Record<string, string>,
	kn: { hello: 'ನಮಸ್ಕಾರ', hear: '{name} ಕೇಳಿ' } as Record<string, string>
}));
vi.mock('#lib/sentences.ts', async (original) => ({
	...(await original<object>()),
	sentencesOf: (tag: 'en' | 'kn') => Promise.resolve(words[tag] ?? {})
}));

import type { Me } from '#lib/api.ts';
import * as m from '#lib/i18n/messages.js';
import { fileOf, keepsBlanks } from '#lib/sentences.ts';
import { currentUser } from '#lib/stores.ts';
import Safer from './safer/+page.svelte';
import Words from './words/+page.svelte';

const type = (label: string, value: string) =>
	fireEvent.input(screen.getByLabelText(label), { target: { value } });
const press = (name: string | RegExp) => fireEvent.click(screen.getByRole('button', { name }));

beforeEach(() => {
	vi.resetAllMocks();
	currentUser.set({ username: 'asha', is_superuser: false } as Me);
	api.ownWords.languages.mockResolvedValue({ data: [] });
	api.ownWords.of.mockResolvedValue({ data: [] });
	api.ownWords.save.mockImplementation((_: string, data: object) => Promise.resolve({ data }));
});

describe('safer login', () => {
	beforeEach(() => {
		api.secondStep.isOn.mockResolvedValue({ data: { on: false } });
		api.secondStep.begin.mockResolvedValue({ data: { secret: 'ABC', address: 'otpauth://x' } });
	});

	it('is on after the code, and shows the spare codes', async () => {
		api.secondStep.turnOn.mockResolvedValue({ data: { spare: ['aa11', 'bb22'] } });
		render(Safer);
		await screen.findByText(m.safer_app());
		await type(m.account_current_password(), 'pw');
		await press(m.safer_start());
		await screen.findByText('ABC');
		expect(screen.queryByText(/Safer login is on/)).not.toBeInTheDocument();
		await type(m.login_code(), '123456');
		await press(m.safer_on());
		expect(await screen.findByText('bb22')).toBeInTheDocument();
		expect(screen.getByText(/Safer login is on/)).toBeInTheDocument();
		expect(screen.queryByText('ABC')).not.toBeInTheDocument();
	});

	it('stays at the code when the code is wrong', async () => {
		api.secondStep.turnOn.mockRejectedValue({ code: 'Wrong.' });
		render(Safer);
		await screen.findByText(m.safer_app());
		await type(m.account_current_password(), 'pw');
		await press(m.safer_start());
		await screen.findByText('ABC');
		await type(m.login_code(), '000000');
		await press(m.safer_on());
		expect(await screen.findByRole('alert')).toHaveTextContent(m.login_code_wrong());
		expect(screen.getByText('ABC')).toBeInTheDocument();
	});
});

describe('correcting the words', () => {
	const kannada = async () => {
		render(Words);
		await fireEvent.click(await screen.findByRole('button', { name: 'ಕನ್ನಡ' }));
		await screen.findByText('Hello');
	};

	it('goes to the next sentence when one is right', async () => {
		await kannada();
		await press(/This is right/);
		expect(await screen.findByText('Hear {name}')).toBeInTheDocument();
		expect(api.ownWords.save).toHaveBeenCalledWith('kn', {
			key: 'hello',
			english: 'Hello',
			text: 'ನಮಸ್ಕಾರ'
		});
		expect(screen.getByText(m.own_progress({ done: '1', all: '2' }))).toBeInTheDocument();
	});

	it('does not take a sentence that lost its blank', async () => {
		await kannada();
		await press(m.own_skip());
		await screen.findByText('Hear {name}');
		await type(m.own_yours(), 'ಕೇಳಿ');
		expect(screen.getByRole('button', { name: m.own_save() })).toBeDisabled();
	});

	it('asks again when the English changed after the correction', async () => {
		api.ownWords.of.mockResolvedValue({
			data: [{ key: 'hello', english: 'Hi', text: 'ಹಾಯ್' }]
		});
		await kannada();
		expect(screen.getByText(m.own_progress({ done: '0', all: '2' }))).toBeInTheDocument();
	});

	it('makes a file with the corrections, in the order of the English one', () => {
		const file = fileOf(words.en, words.kn, { hear: 'ಕೇಳು {name}', gone: 'x' });
		expect(Object.entries(JSON.parse(file) as object)).toEqual([
			['hello', 'ನಮಸ್ಕಾರ'],
			['hear', 'ಕೇಳು {name}']
		]);
		expect(keepsBlanks('{a} of {b}', '{b}: {a}')).toBe(true);
		expect(keepsBlanks('{a}', '{a} {b}')).toBe(false);
	});
});
