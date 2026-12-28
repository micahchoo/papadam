import { render } from '@testing-library/svelte';
import { expect, it } from 'vitest';
import type { MediaStore } from '#lib/api.ts';
import RecordingArt from './RecordingArt.svelte';

const shows = (photo: Partial<MediaStore>): string | null => {
	const recording = { group: { id: 1 }, sound_shape: [], ...photo } as unknown as MediaStore;
	const { container } = render(RecordingArt, { recording });
	return container.querySelector('img')?.getAttribute('src') ?? null;
};

it('a list fetches the small photo and not the large one', () => {
	expect(shows({ cover: '/large.jpg', cover_small: '/small.jpg' })).toBe('/small.jpg');
});

it('a photo from before there were small ones still shows', () => {
	expect(shows({ cover: '/large.jpg', cover_small: null })).toBe('/large.jpg');
	expect(shows({ cover: '/large.jpg' })).toBe('/large.jpg');
});

it('a photo that was taken away does not stay as a small one', () => {
	expect(shows({ cover: null, cover_small: '/small.jpg' })).toBeNull();
});
