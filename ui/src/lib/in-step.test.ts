import { describe, expect, it } from 'vitest';
import { follow, startOf } from './in-step';

function player(currentTime: number, paused: boolean, duration = 60, ended = false) {
	const p = {
		currentTime,
		duration,
		paused,
		ended,
		play: () => ((p.paused = false), Promise.resolve()),
		pause: () => void (p.paused = true)
	};
	return p;
}

describe('follow', () => {
	it('starts and stops the second player with the first', () => {
		const second = player(0, true);
		follow(player(0, false), second, 0);
		expect(second.paused).toBe(false);
		follow(player(0, true), second, 0);
		expect(second.paused).toBe(true);
	});

	it('jumps when they drift apart, and leaves a small gap alone', () => {
		const second = player(20.1, false);
		follow(player(20, false), second, 0);
		expect(second.currentTime).toBe(20.1);
		follow(player(22, false), second, 0);
		expect(second.currentTime).toBe(22);
	});

	it('keeps the difference of two versions of a song', () => {
		const second = player(0, true);
		follow(player(10, false), second, 7);
		expect(second.currentTime).toBe(17);
	});

	it('waits with a version that comes in later, and when it is over', () => {
		const late = player(0, false);
		follow(player(2, false), late, -5);
		expect(late.paused).toBe(true);
		const over = player(59, false);
		follow(player(58, false), over, 5);
		expect(over.paused).toBe(true);
	});

	it('lets the longer second one go on when the first has ended', () => {
		const second = player(40, false);
		follow(player(30, true, 30, true), second, 0);
		expect(second).toMatchObject({ paused: false, currentTime: 40 });
	});

	it('works before the length is known', () => {
		const second = player(0, true, NaN);
		follow(player(0, false), second, 0);
		expect(second.paused).toBe(false);
	});
});

it('startOf gives no time before the start', () => {
	expect(startOf(3)).toBe(0);
	expect(startOf(-3)).toBe(3);
});
