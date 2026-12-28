import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/svelte';
import type { MediaStore } from '#lib/api.ts';
import * as m from '#lib/i18n/messages.js';

const { archive } = vi.hoisted(() => ({ archive: { setCover: vi.fn(), removeCover: vi.fn() } }));
vi.mock('#lib/api.ts', () => ({ archive }));

import CoverPanel from './CoverPanel.svelte';

const bare = { uuid: 'r1', cover: null } as MediaStore;
const covered = { ...bare, cover: '/files/c.jpg' };
const photo = new File(['x'], 'p.jpg', { type: 'image/jpeg' });
const choose = (label: string) =>
	fireEvent.change(screen.getByLabelText(label), { target: { files: [photo] } });

describe('CoverPanel', () => {
	const onchange = vi.fn();
	beforeEach(() => vi.resetAllMocks());

	it('gives the recording with its new photo to the page', async () => {
		archive.setCover.mockResolvedValue({ data: covered });
		render(CoverPanel, { props: { recording: bare, onchange } });
		await choose(m.cover_add());
		await waitFor(() => expect(onchange).toHaveBeenCalledWith(covered));
		expect(archive.setCover).toHaveBeenCalledWith('r1', photo);
	});

	it('says so when the file is not a photo, and changes nothing', async () => {
		archive.setCover.mockRejectedValue(new Error('400'));
		render(CoverPanel, { props: { recording: bare, onchange } });
		await choose(m.cover_add());
		expect(await screen.findByRole('alert')).toHaveTextContent(m.cover_failed());
		expect(onchange).not.toHaveBeenCalled();
	});

	it('takes the photo away, and offers that only when there is one', async () => {
		archive.removeCover.mockResolvedValue({});
		const { rerender } = render(CoverPanel, { props: { recording: bare, onchange } });
		expect(screen.queryByText(m.cover_remove())).toBeNull();
		await rerender({ recording: covered, onchange });
		await fireEvent.click(screen.getByText(m.cover_remove()));
		await waitFor(() => expect(onchange).toHaveBeenCalledWith(bare));
	});
});
