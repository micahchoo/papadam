import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/svelte';
import * as m from '$lib/i18n/messages';

const { setTagPicture } = vi.hoisted(() => ({ setTagPicture: vi.fn() }));
vi.mock('$app/paths', () => ({ base: '' }));
vi.mock('$lib/api', () => ({ groups: { setTagPicture } }));
import TagPictureChoice from './TagPictureChoice.svelte';
import TagPictures from './TagPictures.svelte';

beforeEach(() => vi.clearAllMocks());

describe('pictures above the recordings', () => {
	it('lead to the recordings of that tag in this collection', () => {
		render(TagPictures, {
			props: { groupId: 4, pictures: [{ id: 1, name: 'rain & wind', picture: '🌧️' }] }
		});
		const address = new URL(
			screen.getByRole('link', { name: 'rain & wind' }).getAttribute('href') ?? '',
			'http://x'
		);
		expect(Object.fromEntries(address.searchParams)).toEqual({ tag: 'rain & wind', in: '4' });
	});

	it('take no room when there are none', () => {
		const { container } = render(TagPictures, { props: { groupId: 4, pictures: [] } });
		expect(container.querySelector('*')?.textContent ?? '').toBe('');
		expect(screen.queryByRole('list')).toBeNull();
	});
});

describe('a keeper chooses a picture', () => {
	const props = { groupId: 4, tag: { id: 9, name: 'music' }, chosen: '🥁' };

	it('takes the chosen one away when it is touched again', async () => {
		const onchange = vi.fn();
		setTagPicture.mockResolvedValue({ data: { id: 4 } });
		render(TagPictureChoice, { props: { ...props, onchange } });
		await fireEvent.click(screen.getByRole('button', { name: '🥁', pressed: true }));
		expect(setTagPicture).toHaveBeenCalledWith(4, 9, '');
		await vi.waitFor(() => expect(onchange).toHaveBeenCalledWith({ id: 4 }));
	});

	it('says so when it was not saved', async () => {
		setTagPicture.mockRejectedValue(new Error('offline'));
		const onchange = vi.fn();
		render(TagPictureChoice, { props: { ...props, onchange } });
		await fireEvent.click(screen.getByRole('button', { name: '🎵' }));
		expect(await screen.findByRole('alert')).toHaveTextContent(m.join_failed());
		expect(onchange).not.toHaveBeenCalled();
	});
});
