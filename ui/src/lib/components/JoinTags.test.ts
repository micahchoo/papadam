import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/svelte';
import * as m from '#lib/i18n/messages.js';

const { mergeTags } = vi.hoisted(() => ({ mergeTags: vi.fn() }));
vi.mock('#lib/api.ts', () => ({ groups: { mergeTags } }));
import JoinTags from './JoinTags.svelte';

const tags = [
	{ id: 1, name: 'songs', value: 2 },
	{ id: 2, name: 'song', value: 9 },
	{ id: 3, name: 'rain', value: 4 }
];
const onjoined = vi.fn();
beforeEach(() => {
	vi.clearAllMocks();
	render(JoinTags, { props: { groupId: 7, tags, onjoined } });
});

describe('JoinTags', () => {
	it('joins a guess with two touches, into the word that is used most', async () => {
		mergeTags.mockResolvedValue({});
		await fireEvent.click(screen.getByRole('button', { name: 'songs + song' }));
		await fireEvent.click(
			screen.getByRole('button', { name: m.tags_join_do({ tags: 'songs, song', name: 'song' }) })
		);
		expect(mergeTags).toHaveBeenCalledWith(7, [1, 2], 'song');
		await waitFor(() => expect(onjoined).toHaveBeenCalled());
	});

	it('does nothing with one tag, and says when it did not work', async () => {
		mergeTags.mockRejectedValue(new Error('offline'));
		await fireEvent.click(screen.getByRole('checkbox', { name: 'rain' }));
		expect(screen.queryByLabelText(m.tags_join_name())).toBeNull();
		await fireEvent.click(screen.getByRole('checkbox', { name: 'song' }));
		await fireEvent.input(screen.getByLabelText(m.tags_join_name()), {
			target: { value: 'Rain song' }
		});
		await fireEvent.click(screen.getByRole('button', { name: /rain song/ }));
		expect(mergeTags).toHaveBeenCalledWith(7, [3, 2], 'Rain song');
		expect(await screen.findByRole('alert')).toBeInTheDocument();
		expect(onjoined).not.toHaveBeenCalled();
	});
});
