import { beforeEach, expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/svelte';

const { groups } = vi.hoisted(() => ({
	groups: { map: vi.fn(), setMap: vi.fn(), removeMap: vi.fn() }
}));
vi.mock('$lib/api', () => ({ groups }));
vi.mock('$app/stores', async () => {
	const { readable } = await import('svelte/store');
	return { page: readable({ params: { id: '1' }, url: new URL('http://x/groups/1/map?at=b') }) };
});
vi.mock('$lib/stores', async () => {
	const { readable } = await import('svelte/store');
	return { canChange: readable(() => true) };
});

import * as m from '$lib/i18n/messages';
import Page from './+page.svelte';

const at = (uuid: string, place: string, map_x: number | null) => ({
	uuid,
	name: uuid,
	speaker: '',
	place,
	map_x,
	map_y: map_x
});
const full = {
	picture: '/map.jpg',
	recordings: [at('a', 'Well', 10), at('b', 'School', 80), at('c', 'Far away', null)]
};

beforeEach(() => vi.resetAllMocks());

it('opens at the recording from which the person came, and closes at a second touch', async () => {
	groups.map.mockResolvedValue({ data: full });
	render(Page);
	await fireEvent.load(await screen.findByAltText(m.map_title()));
	const school = screen.getByRole('button', { name: 'School' });
	expect(school).toHaveAttribute('aria-pressed', 'true');
	expect(screen.getByRole('button', { name: 'Well' })).toHaveAttribute('aria-pressed', 'false');
	await fireEvent.click(school);
	expect(school).toHaveAttribute('aria-pressed', 'false');
	// A place that is only a name is in the list, and not on the map
	expect(screen.getByRole('heading', { name: 'Far away' })).toBeInTheDocument();
	expect(screen.queryByRole('button', { name: 'Far away' })).toBeNull();
});

it('says so when the map does not load, and when a new picture is refused', async () => {
	groups.map.mockRejectedValueOnce(new Error('away'));
	const first = render(Page);
	expect(await screen.findByRole('alert')).toHaveTextContent(m.map_failed());
	first.unmount();
	groups.map.mockResolvedValue({ data: { picture: '', recordings: [] } });
	groups.setMap.mockRejectedValue(new Error('no picture'));
	render(Page);
	await fireEvent.change(await screen.findByLabelText(m.map_add()), {
		target: { files: [new File(['x'], 'x.txt')] }
	});
	expect(await screen.findByRole('alert')).toHaveTextContent(m.cover_failed());
});
