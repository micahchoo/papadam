import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/svelte';

const api = vi.hoisted(() => ({ media: vi.fn(), note: vi.fn(), list: vi.fn(), notes: vi.fn() }));
vi.mock('#lib/api.ts', async (original) => ({
	...(await original<object>()),
	archive: { get: api.media, list: api.list },
	annotations: { get: api.note, byMedia: api.notes }
}));

import { embedLine } from '#lib/api.ts';
import type { Annotation, Exhibit, ExhibitBlock, MediaStore } from '#lib/api.ts';
import { nameOfStep, stepsOf } from '#lib/exhibit-steps.ts';
import * as m from '#lib/i18n/messages.js';
import AddParts from './AddParts.svelte';
import EventScreen from './EventScreen.svelte';
import ExhibitWalk from './ExhibitWalk.svelte';

const block = (id: number, more: Partial<ExhibitBlock> = {}): ExhibitBlock => ({
	id,
	block_type: 'media',
	media_uuid: `r${id}`,
	annotation_uuid: null,
	caption: '',
	story: '',
	order: id,
	created_at: '',
	...more
});
const recording = (uuid: string, type = 'audio/mpeg'): MediaStore =>
	({
		uuid,
		name: `Song ${uuid}`,
		speaker: '',
		warning: '',
		file_extension: type,
		upload: `/f/${uuid}`,
		stream_url: '',
		cover: null,
		group: { id: 1 }
	}) as unknown as MediaStore;
const exhibit = (blocks: ExhibitBlock[], story = ''): Exhibit =>
	({ title: 'Monsoon', description: 'Rain', story, blocks }) as Exhibit;

const play = vi.fn(() => Promise.resolve());
const pause = vi.fn();
beforeEach(() => {
	vi.resetAllMocks();
	play.mockResolvedValue(undefined);
	Object.assign(HTMLMediaElement.prototype, { play, pause, load: vi.fn() });
	api.media.mockImplementation((uuid: string) => Promise.resolve({ data: recording(uuid) }));
});
afterEach(() => void vi.useRealTimers());

const sounds = () => [...document.querySelectorAll('audio')];

describe('the parts of an exhibit', () => {
	it('keep their place when one of them is gone', async () => {
		api.media.mockImplementation((uuid: string) =>
			uuid === 'r1' ? Promise.reject(new Error('404')) : Promise.resolve({ data: recording(uuid) })
		);
		const steps = await stepsOf([block(1), block(2)]);
		expect(steps.map((s) => s.recording?.uuid)).toEqual([undefined, 'r2']);
	});

	it('are not asked for again when the exhibit brought them', async () => {
		const note = { uuid: 'n2', annotation_text: 'Rain' } as Annotation;
		const steps = await stepsOf([
			block(1, { recording: recording('r1'), note: null }),
			block(2, { media_uuid: null, annotation_uuid: 'n2', recording: null, note }),
			block(3, { recording: null, note: null })
		]);
		expect(steps.map(nameOfStep)).toEqual(['Song r1', 'Rain', '']);
		expect(api.media).not.toHaveBeenCalled();
		expect(api.note).not.toHaveBeenCalled();
	});

	it('are asked for when the answer is an old one, or the part is new', async () => {
		api.note.mockResolvedValue({ data: { uuid: 'n2', annotation_text: 'Rain' } });
		const steps = await stepsOf([
			block(1),
			block(2, { media_uuid: null, annotation_uuid: 'n2' }),
			block(3, { recording: recording('r3'), note: null })
		]);
		expect(steps.map(nameOfStep)).toEqual(['Song r1', 'Rain', 'Song r3']);
		expect(api.media).toHaveBeenCalledTimes(1);
	});
});

describe('ExhibitWalk', () => {
	async function walk(blocks: ExhibitBlock[], story = '') {
		const onclose = vi.fn();
		render(ExhibitWalk, { exhibit: exhibit(blocks, story), steps: await stepsOf(blocks), onclose });
		return {
			onclose,
			next: () => fireEvent.click(screen.getByText(m.walk_next(), { exact: false }))
		};
	}

	it('goes from the title to the last part, one at a time', async () => {
		const { next, onclose } = await walk([block(1), block(2)]);
		expect(screen.getByText('Monsoon')).toBeTruthy();
		await next();
		expect(screen.getByText('Song r1')).toBeTruthy();
		expect(screen.queryByText('Song r2')).toBeNull();
		await next();
		expect(screen.queryByText(m.walk_next(), { exact: false })).toBeNull();
		await fireEvent.keyDown(window, { key: 'ArrowRight' });
		expect(screen.getByText('Song r2')).toBeTruthy();
		await fireEvent.keyDown(window, { key: 'Escape' });
		expect(onclose).toHaveBeenCalledOnce();
	});

	it('the recording begins only after the guide has spoken', async () => {
		const { next } = await walk([block(1, { story: '/guide' })]);
		await next();
		const [guide, ...others] = sounds();
		expect(guide?.autoplay).toBe(true);
		expect(others).toEqual([]);
		if (guide) await fireEvent.ended(guide);
		await waitFor(() => expect(sounds()[1]?.autoplay).toBe(true));
	});

	it('begins at once when there is no guide', async () => {
		const { next } = await walk([block(1)]);
		await next();
		expect(sounds()[0]?.autoplay).toBe(true);
	});
});

describe('EventScreen', () => {
	const names = () => screen.queryByText(/^Song/)?.textContent;

	it('goes on by itself and begins again after the last one', async () => {
		vi.useFakeTimers();
		render(EventScreen, { recordings: [recording('a'), recording('b')], onclose: vi.fn() });
		for (const next of ['Song b', 'Song a']) {
			const [now] = sounds();
			if (now) await fireEvent.ended(now);
			await vi.advanceTimersByTimeAsync(3_000);
			expect(names()).toBe(next);
		}
	});

	it('a file that does not open, or hangs, does not end the evening', async () => {
		vi.useFakeTimers();
		render(EventScreen, { recordings: [recording('a'), recording('b')], onclose: vi.fn() });
		const [now] = sounds();
		if (now) await fireEvent.error(now);
		await vi.advanceTimersByTimeAsync(3_000);
		expect(names()).toBe('Song b');
		await vi.advanceTimersByTimeAsync(40_000);
		expect(names()).toBe('Song a');
	});

	it('one recording alone plays again', async () => {
		vi.useFakeTimers();
		render(EventScreen, { recordings: [recording('a')], onclose: vi.fn() });
		const [first] = sounds();
		if (first) await fireEvent.ended(first);
		await vi.advanceTimersByTimeAsync(3_000);
		expect(sounds()[0]).not.toBe(first);
	});
});

describe('AddParts', () => {
	it('puts in a recording, or one of its notes', async () => {
		api.list.mockResolvedValue({ data: { results: [recording('a')], next: null } });
		const note = {
			uuid: 'n1',
			annotation_text: '<p>Her <b>voice</b></p>',
			annotation_type: 'text'
		};
		api.notes.mockResolvedValue({ data: [note] });
		const onadd = vi.fn();
		render(AddParts, { groupId: 1, busy: false, onadd });
		await fireEvent.click(await screen.findByLabelText(`${m.exedit_put()}: Song a`));
		expect(onadd).toHaveBeenLastCalledWith({ recording: recording('a') });
		const details = screen.getByText(m.exedit_notes()).closest('details');
		if (details) details.open = true;
		if (details) await fireEvent(details, new Event('toggle'));
		await fireEvent.click(
			(await screen.findByText('Her voice')).parentElement?.querySelector(
				'button'
			) as HTMLButtonElement
		);
		expect(onadd).toHaveBeenLastCalledWith({ note });
	});
});

describe('the line for another website', () => {
	it('a name cannot add anything to it', () => {
		const line = embedLine('u1', '"><script>x</script>');
		const page = new DOMParser().parseFromString(line, 'text/html');
		expect(page.querySelector('script')).toBeNull();
		expect(page.body.children).toHaveLength(1);
		expect(page.querySelector('iframe')?.src).toMatch(/\/api\/v1\/embed\/u1\/$/);
	});
});
