import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/svelte';
import type { MediaStore } from '#lib/api.ts';

const mocks = vi.hoisted(() => ({
	archive: {
		setChapters: vi.fn(),
		clip: vi.fn(),
		cleanSound: vi.fn(),
		removeCleanSound: vi.fn(),
		hideVoice: vi.fn(),
		hideFaces: vi.fn(),
		get: vi.fn()
	},
	jobStatus: vi.fn()
}));
vi.mock('#lib/api.ts', () => ({
	archive: mocks.archive,
	events: { jobStatus: mocks.jobStatus },
	shareAddress: (_: string, uuid: string) => `http://x/share/${uuid}/`
}));
vi.mock('#lib/stores.ts', async () => ({
	playbackPosition: (await import('svelte/store')).writable(0)
}));

import type { Writable } from 'svelte/store';
import * as m from '#lib/i18n/messages.js';
import { playbackPosition } from '#lib/stores.ts';
import Chapters from './Chapters.svelte';
import ClipMaker from './ClipMaker.svelte';
import FacePanel from './FacePanel.svelte';
import SoundPanel from './SoundPanel.svelte';

const { archive } = mocks;
const recording = (more: object = {}) =>
	({
		uuid: 'u1',
		name: 'Song: of Sita',
		file_extension: 'audio/mpeg',
		is_public: true,
		group: { id: 1, name: 'Old songs', is_public: true },
		...more
	}) as unknown as MediaStore;
const at = (seconds: number) => (playbackPosition as Writable<number>).set(seconds);
const parts = [
	{ start: 0, name: 'Hello', picture: '' },
	{ start: 60, name: 'The flood', picture: '💧' }
];

beforeEach(() => {
	vi.resetAllMocks();
	at(0);
	URL.createObjectURL = vi.fn(() => 'blob:part');
	URL.revokeObjectURL = vi.fn();
});

describe('Chapters', () => {
	const show = (canEdit: boolean, more: object = { chapters: parts }) => {
		const onseek = vi.fn();
		render(Chapters, { recording: recording(more), canEdit, onseek, onchange: vi.fn() });
		return onseek;
	};

	it('shows which part plays, and jumps to another', async () => {
		at(61);
		const onseek = show(false);
		expect(screen.getByRole('button', { current: true })).toHaveTextContent('The flood');
		await fireEvent.click(screen.getByRole('button', { name: /Hello/ }));
		expect(onseek).toHaveBeenCalledWith(0);
		expect(screen.getAllByRole('button')).toHaveLength(parts.length);
	});

	it('starts the new part where the person was when they began to write', async () => {
		archive.setChapters.mockImplementation((_: string, chapters: unknown) =>
			Promise.resolve({ data: recording({ chapters }) })
		);
		show(true);
		at(75.44);
		await fireEvent.click(await screen.findByText(m.chapters_new({ time: '1:15' })));
		at(99);
		await fireEvent.input(screen.getByRole('textbox'), { target: { value: 'The well' } });
		await fireEvent.click(screen.getByText('🌧️'));
		await fireEvent.click(screen.getByText(m.chapters_save()));
		expect(archive.setChapters).toHaveBeenCalledWith('u1', [
			...parts,
			{ start: 75.4, name: 'The well', picture: '🌧️' }
		]);
		expect(await screen.findByRole('button', { name: /The well.*1:15/ })).toBeInTheDocument();
	});

	it('opens the part that starts here already, instead of replacing it', async () => {
		show(true);
		await fireEvent.click(screen.getByText(m.chapters_new({ time: '0:00' })));
		expect(screen.getByRole<HTMLInputElement>('textbox').value).toBe('Hello');
	});

	it('keeps what the person wrote when it was not stored', async () => {
		archive.setChapters.mockRejectedValue(new Error('offline'));
		show(true, {});
		await fireEvent.click(screen.getByText(m.chapters_new({ time: '0:00' })));
		await fireEvent.input(screen.getByRole('textbox'), { target: { value: 'The well' } });
		await fireEvent.click(screen.getByText(m.chapters_save()));
		expect(await screen.findByRole('alert')).toBeInTheDocument();
		expect(screen.getByRole<HTMLInputElement>('textbox').value).toBe('The well');
	});

	it('takes no room for a listener when there are no parts', () => {
		show(false, {});
		expect(document.querySelector('section')).toBeNull();
	});
});

describe('ClipMaker', () => {
	it('makes a part from where the person listens, with a link to that second', async () => {
		archive.clip.mockResolvedValue({ data: new Blob(['x']) });
		render(ClipMaker, { recording: recording() });
		at(42.7);
		await fireEvent.click(await screen.findByText(m.clip_seconds({ seconds: '30', time: '0:42' })));
		expect(archive.clip).toHaveBeenCalledWith('u1', 42.7, 30);
		expect(await screen.findByText(m.clip_save())).toHaveAttribute('download', 'Song of Sita.m4a');
		expect(screen.getByText('http://x/share/u1/?t=42')).toBeInTheDocument();
	});

	it('gives no link that others cannot open, and says that one must ask', async () => {
		archive.clip.mockResolvedValue({ data: new Blob(['x']) });
		render(ClipMaker, { recording: recording({ is_public: false, licence: 'ask' }) });
		expect(screen.getByText(m.clip_ask())).toBeInTheDocument();
		await fireEvent.click(screen.getByText(m.clip_seconds({ seconds: '15', time: '0:00' })));
		await screen.findByText(m.clip_save());
		expect(document.body.textContent).not.toContain('http://x');
	});

	it('says so when it cannot be made', async () => {
		archive.clip.mockRejectedValue(new Error('no'));
		render(ClipMaker, { recording: recording() });
		await fireEvent.click(screen.getByText(m.clip_seconds({ seconds: '60', time: '0:00' })));
		expect(await screen.findByRole('alert')).toBeInTheDocument();
	});
});

describe('SoundPanel', () => {
	const ends = (status: string) => mocks.jobStatus.mockResolvedValue({ data: { status } });

	it('makes a clearer sound and shows it', async () => {
		ends('complete');
		archive.cleanSound.mockResolvedValue({ data: { job_id: 'j' } });
		archive.get.mockResolvedValue({ data: recording({ clean_sound: 'c.m4a' }) });
		const onchange = vi.fn();
		render(SoundPanel, { recording: recording(), onchange });
		await fireEvent.click(screen.getByText(m.clean_make()));
		await vi.waitFor(() =>
			expect(onchange).toHaveBeenCalledWith(expect.objectContaining({ clean_sound: 'c.m4a' }))
		);
	});

	it('closes the original unless the person says no, and does not suggest the old name', async () => {
		ends('complete');
		archive.hideVoice.mockResolvedValue({ data: { job_id: 'j', uuid: 'new' } });
		archive.get.mockResolvedValue({ data: recording({ is_public: false }) });
		render(SoundPanel, { recording: recording(), onchange: vi.fn() });
		expect(screen.getByRole<HTMLInputElement>('textbox').value).not.toContain('Sita');
		await fireEvent.click(screen.getByText(m.hide_do()));
		expect(archive.hideVoice).toHaveBeenCalledWith('u1', expect.any(String), true);
		expect(await screen.findByText(m.hide_ready())).toHaveAttribute(
			'href',
			expect.stringMatching(/groups\/1\/media\/new$/)
		);
	});

	it('gives no link to a recording that was not made', async () => {
		ends('failed');
		archive.hideVoice.mockResolvedValue({ data: { job_id: 'j', uuid: 'new' } });
		archive.get.mockResolvedValue({ data: recording() });
		render(SoundPanel, { recording: recording(), onchange: vi.fn() });
		await fireEvent.click(screen.getByText(m.hide_do()));
		expect(await screen.findByRole('alert')).toHaveTextContent(m.sound_failed());
		expect(screen.queryByText(m.hide_ready())).toBeNull();
	});

	it('does not offer a clearer sound for a video', () => {
		render(SoundPanel, {
			recording: recording({ file_extension: 'video/mp4' }),
			onchange: vi.fn()
		});
		expect(screen.queryByText(m.clean_make())).toBeNull();
		expect(screen.getByText(m.hide_do())).toBeInTheDocument();
	});
});

describe('FacePanel', () => {
	const box = { left: 0, top: 0, width: 200, height: 100 } as DOMRect;
	async function show(kind: string) {
		mocks.jobStatus.mockResolvedValue({ data: { status: 'complete' } });
		archive.hideFaces.mockResolvedValue({ data: { job_id: 'j', uuid: 'new' } });
		archive.get.mockResolvedValue({ data: recording({ is_public: false }) });
		const onchange = vi.fn();
		render(FacePanel, { recording: recording({ file_extension: kind, upload: '/f' }), onchange });
		const details = screen.getByText(m.faces_title()).closest('details') as HTMLDetailsElement;
		details.open = true;
		await fireEvent(details, new Event('toggle'));
		const area = await screen.findByRole('application');
		area.getBoundingClientRect = () => box;
		const draw = async (a: [number, number], b: [number, number]) => {
			await fireEvent.pointerDown(area, { clientX: a[0], clientY: a[1] });
			await fireEvent.pointerUp(area, { clientX: b[0], clientY: b[1] });
		};
		return { draw, onchange, make: () => screen.getByText(m.faces_do()) };
	}

	it('hides what the person drew over, and suggests no name of a person', async () => {
		const { draw, make, onchange } = await show('image/png');
		expect(make()).toBeDisabled();
		await draw([20, 10], [60, 50]);
		await draw([100, 10], [140, 50]);
		await fireEvent.click(screen.getAllByText(m.faces_remove())[0] as HTMLElement);
		await fireEvent.click(make());
		const [uuid, name, close, areas] = archive.hideFaces.mock.calls[0] as [
			string,
			string,
			boolean,
			unknown
		];
		expect([uuid, close]).toEqual(['u1', true]);
		expect(name).not.toContain('Sita');
		expect(areas).toEqual([{ x: 50, y: 10, w: 20, h: 40 }]);
		expect((await screen.findByText(m.faces_ready())).getAttribute('href')).toMatch(/media\/new$/);
		expect(onchange).toHaveBeenCalled();
	});

	it('an end before the start is not sent', async () => {
		const { draw, make } = await show('video/mp4');
		await draw([20, 10], [60, 50]);
		expect(make()).toBeEnabled();
		await fireEvent.click(screen.getByText(m.faces_until())); // it ends at second 0
		expect(make()).toBeDisabled();
	});
});
