import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/svelte';
import * as m from '#lib/i18n/messages.js';

const { list, add, remove, stores } = vi.hoisted(() => {
	const constant = <T>(box: { value: T }) => ({
		subscribe: (run: (v: T) => void) => {
			run(box.value);
			return () => undefined;
		}
	});
	const boxes = { signedIn: { value: true }, position: { value: 42.04 }, duration: { value: 100 } };
	return {
		list: vi.fn(),
		add: vi.fn(),
		remove: vi.fn(),
		stores: {
			boxes,
			isAuthenticated: constant(boxes.signedIn),
			playbackPosition: constant(boxes.position),
			selectedMediaDuration: constant(boxes.duration)
		}
	};
});
vi.mock('#lib/api.ts', () => ({ reactions: { list, add, remove } }));
vi.mock('#lib/stores.ts', () => stores);
import ReactionBar from './ReactionBar.svelte';

const touch = (id: number, at: number, mine = false, kind = 'heart') => ({ id, at, mine, kind });
const onseek = vi.fn();
const show = () => render(ReactionBar, { props: { uuid: 'r1', onseek } });

beforeEach(() => {
	vi.clearAllMocks();
	stores.boxes.signedIn.value = true;
	list.mockResolvedValue({ data: [] });
	remove.mockResolvedValue({});
});

describe('ReactionBar', () => {
	it('puts a touch at the moment that plays, and takes it away again', async () => {
		add.mockResolvedValue({ data: touch(5, 42, true) });
		show();
		await fireEvent.click(screen.getByRole('button', { name: m.touch_heart() }));
		expect(add).toHaveBeenCalledWith('r1', 'heart', 42);
		expect(
			await screen.findByRole('button', { name: m.touch_go({ time: '0:42', count: 1 }) })
		).toBeInTheDocument();
		await fireEvent.click(screen.getByRole('button', { name: m.touch_undo() }));
		expect(remove).toHaveBeenCalledWith(5);
		expect(screen.queryByRole('button', { name: /0:42/ })).toBeNull();
	});

	it('goes to the first of the touches that are close together', async () => {
		list.mockResolvedValue({ data: [touch(1, 15), touch(2, 12), touch(3, 100)] });
		show();
		await fireEvent.click(
			await screen.findByRole('button', { name: m.touch_go({ time: '0:12', count: 2 }) })
		);
		expect(onseek).toHaveBeenCalledWith(12);
		// The very last second has a place too
		expect(
			screen.getByRole('button', { name: m.touch_go({ time: '1:40', count: 1 }) })
		).toBeInTheDocument();
		// Somebody else's touch is not mine to take away
		expect(screen.queryByRole('button', { name: m.touch_undo() })).toBeNull();
	});

	it('says when a touch was not kept', async () => {
		add.mockRejectedValue(new Error('offline'));
		show();
		await fireEvent.click(screen.getByRole('button', { name: m.touch_star() }));
		expect(await screen.findByRole('alert')).toBeInTheDocument();
	});

	it('shows a visitor nothing to press when nobody touched it', async () => {
		stores.boxes.signedIn.value = false;
		show();
		await Promise.resolve();
		expect(screen.queryByRole('region')).toBeNull();
	});
});
