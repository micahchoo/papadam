import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

const clearSession = vi.hoisted(() => vi.fn(() => Promise.resolve()));
vi.mock('#lib/api.ts', () => ({ clearSession }));

import { DEVICE_LANGUAGE } from './language';
import { forgetPerson, setShared, watchQuiet, whileWorking } from './shared-phone';
import { large } from './this-phone';

const QUIET = 10_000;

beforeEach(() => {
	vi.useFakeTimers();
	localStorage.clear();
	setShared(true);
});
afterEach(() => vi.useRealTimers());

describe('forgetPerson', () => {
	it('takes away what belongs to the person, and leaves what belongs to the phone', async () => {
		localStorage.setItem(DEVICE_LANGUAGE, 'kn');
		large.set(true);
		localStorage.setItem('papadam:guide-seen', '1');
		localStorage.setItem('papadam:stopped-at', '[["uuid",40]]');
		localStorage.setItem('something new that nobody thought of', 'x');
		await forgetPerson();
		expect(clearSession).toHaveBeenCalled();
		expect(Object.keys(localStorage).sort()).toEqual(
			[DEVICE_LANGUAGE, 'papadam:large', 'papadam:shared-phone'].sort()
		);
	});
});

describe('a phone that becomes one for several people', () => {
	const erased = vi.fn(() => Promise.resolve(true));
	beforeEach(() => {
		erased.mockClear();
		vi.stubGlobal('caches', { delete: erased });
	});
	afterEach(() => vi.unstubAllGlobals());

	it('erases what waits for a lost login', () => {
		setShared(true);
		expect(erased).toHaveBeenCalled();
	});
	it('leaves what the person who is logged in keeps', () => {
		localStorage.setItem('access_token', 'a');
		setShared(true);
		expect(erased).not.toHaveBeenCalled();
	});
});

describe('a turn that nobody ends', () => {
	const watch = (somebody = () => true) => {
		const end = vi.fn();
		return { end, stop: watchQuiet(somebody, end, QUIET) };
	};

	it('ends once when nobody touches the phone', () => {
		const { end } = watch();
		vi.advanceTimersByTime(QUIET * 5);
		expect(end).toHaveBeenCalledOnce();
	});

	it('goes on while somebody touches it, or listens', () => {
		const player = document.body.appendChild(document.createElement('audio'));
		const { end, stop } = watch();
		for (let n = 0; n < 6; n++) {
			vi.advanceTimersByTime(QUIET * 0.6);
			if (n % 2) window.dispatchEvent(new Event('pointerdown'));
			// It does not go up to the window
			else player.dispatchEvent(new Event('timeupdate'));
		}
		expect(end).not.toHaveBeenCalled();
		stop();
	});

	it('does not end a recording or an upload', async () => {
		const { end, stop } = watch();
		let finish: (v: unknown) => void = () => undefined;
		const work = whileWorking(new Promise((r) => (finish = r)));
		vi.advanceTimersByTime(QUIET * 5);
		expect(end).not.toHaveBeenCalled();
		finish(null);
		await work;
		vi.advanceTimersByTime(QUIET * 0.5);
		expect(end).not.toHaveBeenCalled();
		stop();
	});

	it('never ends on a phone of one person, and waits for somebody to log in', () => {
		let someone = false;
		const { end } = watch(() => someone);
		vi.advanceTimersByTime(QUIET * 5);
		someone = true;
		window.dispatchEvent(new Event('keydown'));
		setShared(false);
		vi.advanceTimersByTime(QUIET * 5);
		expect(end).not.toHaveBeenCalled();
		setShared(true);
		vi.advanceTimersByTime(QUIET * 2);
		expect(end).toHaveBeenCalledOnce();
	});
});
