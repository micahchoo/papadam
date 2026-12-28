import { describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/svelte';
import * as m from '#lib/i18n/messages.js';
import SoundShape from './SoundShape.svelte';

function show(over: object = {}) {
	const onseek = vi.fn();
	render(SoundShape, {
		props: { shape: [0, 50, 100, 20], duration: 200, position: 50, parts: [], onseek, ...over }
	});
	const slider = screen.getByRole('slider', { name: m.shape_label() });
	slider.getBoundingClientRect = () => ({ left: 100, width: 400 }) as DOMRect;
	return { onseek, slider };
}

describe('SoundShape', () => {
	it('goes to the place that the person touches', async () => {
		const { onseek, slider } = show();
		await fireEvent.click(slider, { clientX: 300 });
		expect(onseek).toHaveBeenCalledWith(100);
	});

	it('works with the keyboard and stays inside the recording', async () => {
		const { onseek, slider } = show({ position: 198 });
		await fireEvent.keyDown(slider, { key: 'ArrowRight' });
		expect(onseek).toHaveBeenLastCalledWith(200);
		await fireEvent.keyDown(slider, { key: 'ArrowLeft' });
		expect(onseek).toHaveBeenLastCalledWith(193);
		await fireEvent.keyDown(slider, { key: 'Home' });
		expect(onseek).toHaveBeenLastCalledWith(0);
	});

	it('says the time in words that a person can follow', () => {
		const { slider } = show({ position: 65 });
		expect(slider).toHaveAttribute('aria-valuetext', '1:05 / 3:20');
	});

	it('does nothing before the length is known', async () => {
		const { onseek, slider } = show({ duration: 0 });
		await fireEvent.click(slider, { clientX: 300 });
		expect(onseek).not.toHaveBeenCalled();
	});

	it('marks the part that a person draws, in both directions, and does not jump there', async () => {
		const onmark = vi.fn();
		const { onseek, slider } = show({ onmark });
		await fireEvent.pointerDown(slider, { clientX: 300, button: 0 });
		await fireEvent.pointerMove(slider, { clientX: 200 });
		await fireEvent.pointerUp(slider, { clientX: 200 });
		await fireEvent.click(slider, { clientX: 200 });
		expect(onmark).toHaveBeenCalledWith([50, 100]);
		expect(onseek).not.toHaveBeenCalled();
	});

	it('takes a finger that shakes for a touch', async () => {
		const onmark = vi.fn();
		const { onseek, slider } = show({ onmark });
		await fireEvent.pointerDown(slider, { clientX: 300, button: 0 });
		await fireEvent.pointerMove(slider, { clientX: 304 });
		await fireEvent.pointerUp(slider, { clientX: 304 });
		await fireEvent.click(slider, { clientX: 304 });
		expect(onmark).not.toHaveBeenCalled();
		expect(onseek).toHaveBeenCalled();
	});
});
