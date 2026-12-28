import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/svelte';

const { setMark } = vi.hoisted(() => ({ setMark: vi.fn() }));
vi.mock('#lib/api.ts', () => ({ groups: { setMark } }));
const guide = vi.hoisted(() => ({
	say: vi.fn(),
	playTune: vi.fn(() => Promise.resolve()),
	beQuiet: vi.fn(),
	closeGuide: vi.fn()
}));
vi.mock('#lib/guide.ts', () => guide);

import type { Group } from '#lib/api.ts';
import * as m from '#lib/i18n/messages.js';
import { lowData } from '#lib/this-phone.ts';
import Cover from './Cover.svelte';
import FirstVisit from './FirstVisit.svelte';
import MarkPanel from './MarkPanel.svelte';
import AnnotationMedia from './primitives/AnnotationMedia.svelte';

beforeEach(() => {
	vi.clearAllMocks();
	guide.say.mockResolvedValue(true);
});
afterEach(() => lowData.set(false));

describe('a phone that uses little data', () => {
	it('fetches a picture only at a touch, and the touch does not open the link around it', async () => {
		lowData.set(true);
		const { container } = render(Cover, { src: '/a.jpg' });
		expect(container.querySelector('img')).toBeNull();
		const went = !(await fireEvent.click(screen.getByRole('button')));
		expect(went).toBe(true); // the browser does nothing more with this touch
		expect(container.querySelector('img')?.getAttribute('src')).toBe('/a.jpg');
	});

	it('does not touch a spoken note before somebody wants it', async () => {
		lowData.set(true);
		const { container } = render(AnnotationMedia, { src: '/a.mp3', mediaType: 'audio' });
		expect(container.querySelector('audio')).toBeNull();
		await fireEvent.click(screen.getByRole('button'));
		expect(container.querySelector('audio')).not.toBeNull();
	});
});

describe('MarkPanel', () => {
	const group = { id: 3, mark: { colour: 1, shape: 'circle', picture: '🥁' } } as unknown as Group;

	it('changes one part and keeps the others', async () => {
		const onchange = vi.fn();
		setMark.mockResolvedValue({ data: group });
		render(MarkPanel, { group, onchange });
		await fireEvent.click(screen.getByLabelText(m.mark_star()));
		expect(setMark).toHaveBeenCalledWith(3, { colour: 1, shape: 'star', picture: '🥁' });
		await waitFor(() => expect(onchange).toHaveBeenCalledWith(group));
	});

	it('says when it did not work', async () => {
		setMark.mockRejectedValue(new Error());
		render(MarkPanel, { group, onchange: vi.fn() });
		await fireEvent.click(screen.getByLabelText(m.mark_star()));
		expect(await screen.findByRole('alert')).toBeTruthy();
	});
});

describe('FirstVisit', () => {
	it('says each step aloud and ends at the collections', async () => {
		const onend = vi.fn();
		render(FirstVisit, { onend });
		expect(guide.say).toHaveBeenLastCalledWith(m.guide_listen(), 'en');
		for (let n = 0; n < 3; n++)
			await fireEvent.click(screen.getByText(m.guide_next(), { exact: false }));
		expect(guide.say).toHaveBeenLastCalledWith(m.guide_end(), 'en');
		expect(onend).not.toHaveBeenCalled();
		await fireEvent.click(screen.getByText(m.guide_done(), { exact: false }));
		expect(onend).toHaveBeenCalledOnce();
		expect(guide.closeGuide).toHaveBeenCalledOnce();
	});

	it('asks to read when the phone has no voice for the language', async () => {
		guide.say.mockResolvedValue(false);
		render(FirstVisit, { onend: vi.fn() });
		expect(await screen.findByText(m.guide_no_voice())).toBeTruthy();
	});
});
