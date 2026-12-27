/** One offer at a time to take back what the person just did. */

import { writable } from 'svelte/store';

export interface UndoOffer {
	text: string;
	undo: () => Promise<unknown>;
}

export const undoOffer = writable<UndoOffer | null>(null);

export function offerUndo(text: string, undo: () => Promise<unknown>): void {
	undoOffer.set({ text, undo });
}
