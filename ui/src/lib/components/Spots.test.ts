import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, within } from '@testing-library/svelte';
import type { Writable } from 'svelte/store';
import type { Annotation } from '#lib/api.ts';

const annotations = vi.hoisted(() => ({ create: vi.fn() }));
vi.mock('#lib/api.ts', () => ({ annotations }));
vi.mock('#lib/stores.ts', async () => {
	const { writable } = await import('svelte/store');
	return {
		playbackPosition: writable(0),
		selectedMediaDuration: writable(60),
		defaultQuality: writable('auto')
	};
});

import * as m from '#lib/i18n/messages.js';
import { playbackPosition } from '#lib/stores.ts';
import SpotLayer from './SpotLayer.svelte';
import Page from './Spots.page.svelte';

const at = (seconds: number) => (playbackPosition as Writable<number>).set(seconds);
const note = (uuid: string, media_target: string, more: object = {}) =>
	({
		uuid,
		media_target,
		annotation_text: uuid,
		names_person: false,
		...more
	}) as unknown as Annotation;

beforeEach(() => {
	vi.resetAllMocks();
	at(0);
	HTMLElement.prototype.setPointerCapture = vi.fn();
});

describe('SpotLayer', () => {
	const show = (notes: Annotation[], pointing = false) =>
		render(SpotLayer, { notes, pointing, drawn: null, chosen: '' });

	it('shows each place at its time only, and none for a note without a place', async () => {
		show([note('hat', 't=5,8&xywh=percent:1,1,5,5'), note('song', 't=0,60')]);
		expect(screen.queryByRole('button')).toBeNull();
		at(6);
		expect(await screen.findByRole('button', { name: 'hat' })).toBeInTheDocument();
	});

	it('can be used with the keys, without a pointer', async () => {
		const { container } = show([], true);
		const area = screen.getByRole('button', { name: m.spot_area() });
		await fireEvent.keyDown(area, { key: 'ArrowRight' });
		const first = container.querySelector<HTMLElement>('div.spot')?.style.left;
		await fireEvent.keyDown(area, { key: 'ArrowRight' });
		expect(
			parseFloat(container.querySelector<HTMLElement>('div.spot')?.style.left ?? '')
		).toBeGreaterThan(parseFloat(first ?? ''));
	});
});

describe('SpotPanel', () => {
	const show = (props: object = {}) => {
		const calls = { onpoint: vi.fn(), onadd: vi.fn() };
		render(Page, { notes: [], mayAdd: true, timed: false, ...calls, ...props });
		return calls;
	};
	/** The circle in the middle, set with the keys */
	const circle = () =>
		fireEvent.keyDown(screen.getByRole('button', { name: m.spot_area() }), { key: 'Enter' });
	const middle = 'xywh=percent:44,44,12,12';
	const write = async (text: string) => {
		await fireEvent.input(screen.getByRole('textbox'), { target: { value: text } });
		await fireEvent.click(screen.getByText(m.note_add()));
	};
	const sent = () =>
		Object.fromEntries((annotations.create.mock.calls[0]?.[0] as FormData).entries());

	it('names a person in a photo, and keeps the name as plain words', async () => {
		annotations.create.mockResolvedValue({ data: note('n', 'xywh=percent:10,10,12,12') });
		const { onadd } = show();
		await fireEvent.click(screen.getByText(new RegExp(m.spot_person())));
		expect(screen.getByRole('status')).toHaveTextContent(m.spot_how());
		await circle();
		await write('Sita <b>& co');
		expect(sent()).toMatchObject({
			names_person: 'true',
			media_target: middle,
			annotation_text: 'Sita &lt;b>&amp; co'
		});
		await vi.waitFor(() => expect(onadd).toHaveBeenCalledOnce());
	});

	it('keeps the moment of a video when the person began to point', async () => {
		annotations.create.mockResolvedValue({ data: note('n', '') });
		at(20);
		const { onpoint } = show({ timed: true });
		await fireEvent.click(screen.getByText(new RegExp(m.spot_thing())));
		expect(onpoint).toHaveBeenCalled();
		at(25);
		await circle();
		await write('the old plough');
		expect(sent()).toMatchObject({ media_target: `t=20,23&${middle}` });
		expect(sent()).not.toHaveProperty('names_person');
	});

	it('keeps the words and the circle when it was not sent', async () => {
		annotations.create.mockRejectedValue(new Error('refused'));
		show();
		await fireEvent.click(screen.getByText(new RegExp(m.spot_thing())));
		await circle();
		await write('plough');
		expect(await screen.findByRole('alert')).toBeInTheDocument();
		expect(screen.getByRole<HTMLInputElement>('textbox').value).toBe('plough');
	});

	it('lists the people for a visitor, who cannot add', async () => {
		const people = [
			note('Sita', 'xywh=percent:1,1,5,5', { names_person: true }),
			note('', 'xywh=percent:9,9,5,5', { names_person: true }),
			note('hat', 'xywh=percent:20,20,5,5')
		];
		show({ mayAdd: false, notes: people });
		const panel = within(document.querySelector('section') ?? document.body);
		expect(panel.getAllByRole('button').map((b) => b.textContent?.trim())).toEqual([
			'Sita',
			m.spot_spoken()
		]);
		await fireEvent.click(panel.getByText('Sita'));
		expect(screen.getByRole('status')).toHaveTextContent('Sita');
	});
});
