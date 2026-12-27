import { beforeEach, describe, expect, it, vi } from 'vitest';
import { placeIn, rememberPlace } from './resume';

beforeEach(() => localStorage.clear());

describe('where a person stopped', () => {
	it('is remembered for each recording', () => {
		rememberPlace('a', 100.7, 600);
		rememberPlace('b', 50, 600);
		rememberPlace('a', 200, 600);
		expect(placeIn('a', 600)).toBe(200);
		expect(placeIn('b', 600)).toBe(50);
		expect(placeIn('c', 600)).toBeNull();
	});

	it.each([
		['only begun', 5],
		['heard to the end', 595]
	])('a recording that was %s begins at the start', (_, seconds) => {
		rememberPlace('a', 100, 600);
		rememberPlace('a', seconds, 600);
		expect(placeIn('a', 600)).toBeNull();
	});

	it('is not used when the recording is now shorter', () => {
		rememberPlace('a', 500, 600);
		expect(placeIn('a', 400)).toBeNull();
	});

	it('does not grow without end', () => {
		for (let i = 0; i < 300; i++) rememberPlace(`r${i}`, 100, 600);
		expect(placeIn('r0', 600)).toBeNull();
		expect(placeIn('r299', 600)).toBe(100);
	});

	it('a damaged or full storage does not stop the player', () => {
		localStorage.setItem('papadam:stopped-at', '{broken');
		expect(placeIn('a', 600)).toBeNull();
		const full = vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => {
			throw new Error('full');
		});
		expect(() => rememberPlace('a', 100, 600)).not.toThrow();
		full.mockRestore();
	});
});
