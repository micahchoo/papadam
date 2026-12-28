import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/svelte';
import { offerUndo, undoOffer } from '#lib/undo.ts';
import UndoBar from './UndoBar.svelte';

beforeEach(() => {
	vi.useFakeTimers();
	undoOffer.set(null);
	render(UndoBar);
});
afterEach(() => vi.useRealTimers());

const later = (ms: number) => vi.advanceTimersByTimeAsync(ms);

describe('UndoBar', () => {
	it('takes it back once and goes away', async () => {
		const undo = vi.fn().mockResolvedValue(undefined);
		offerUndo('Note deleted', undo);
		await later(0);
		await fireEvent.click(screen.getByText('Undo'));
		await later(0);
		expect(undo).toHaveBeenCalledTimes(1);
		expect(screen.queryByText('Undo')).toBeNull();
	});

	it('goes away alone, and a new offer gets its full time', async () => {
		offerUndo('First', vi.fn());
		await later(8_000);
		offerUndo('Second', vi.fn());
		await later(8_000);
		expect(screen.getByText('Second')).toBeInTheDocument();
		await later(3_000);
		expect(screen.queryByText('Second')).toBeNull();
	});

	it('waits for a person who is about to press it', async () => {
		offerUndo('Note deleted', vi.fn());
		await later(0);
		await fireEvent.focusIn(screen.getByText('Undo'));
		await later(60_000);
		expect(screen.getByText('Undo')).toBeInTheDocument();
	});

	it('says that it failed and can be pressed again', async () => {
		const undo = vi.fn().mockRejectedValueOnce(new Error('offline')).mockResolvedValue(undefined);
		offerUndo('Note deleted', undo);
		await later(0);
		await fireEvent.click(screen.getByText('Undo'));
		await later(0);
		expect(screen.getByRole('status')).toHaveTextContent(/did not work/);
		await fireEvent.click(screen.getByText('Undo'));
		await later(0);
		expect(screen.queryByText('Undo')).toBeNull();
	});
});
