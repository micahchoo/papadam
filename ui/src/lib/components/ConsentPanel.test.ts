import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/svelte';
import type { MediaStore } from '#lib/api.ts';

const archive = vi.hoisted(() => ({
	giveConsent: vi.fn(),
	consent: vi.fn(),
	removeConsent: vi.fn()
}));
vi.mock('#lib/api.ts', () => ({ archive }));
vi.mock('#lib/stores.ts', async () => ({
	dateLocale: (await import('svelte/store')).readable('en')
}));

import ConsentPanel from './ConsentPanel.svelte';

const recording = { uuid: 'r1', consent_at: null } as MediaStore;
const given = { ...recording, consent_at: '2026-01-02T00:00:00Z' };
const yes = new File(['yes'], 'yes.webm', { type: 'audio/webm' });
const onchange = vi.fn();
const choose = () =>
	fireEvent.change(screen.getByLabelText('Recording'), { target: { files: [yes] } });

beforeEach(() => vi.resetAllMocks());

describe('ConsentPanel', () => {
	it('keeps the yes with the recording', async () => {
		archive.giveConsent.mockResolvedValue({ data: given });
		render(ConsentPanel, { recording, onchange });
		await choose();
		await waitFor(() => expect(onchange).toHaveBeenCalledWith(given));
		expect(archive.giveConsent).toHaveBeenCalledWith('r1', yes);
	});

	it('does not lose the voice when it was not sent', async () => {
		archive.giveConsent
			.mockRejectedValueOnce(new Error('offline'))
			.mockResolvedValue({ data: given });
		render(ConsentPanel, { recording, onchange });
		await choose();
		expect(await screen.findByRole('alert')).toBeInTheDocument();
		await fireEvent.click(screen.getByText('Try again'));
		await waitFor(() => expect(onchange).toHaveBeenCalled());
		expect(archive.giveConsent).toHaveBeenLastCalledWith('r1', yes);
	});

	it('takes nothing away before the second tap', async () => {
		archive.removeConsent.mockResolvedValue({});
		render(ConsentPanel, { recording: given, onchange });
		await fireEvent.click(screen.getByText('Remove'));
		expect(archive.removeConsent).not.toHaveBeenCalled();
		await fireEvent.click(screen.getByText('Erase the yes'));
		await waitFor(() => expect(onchange).toHaveBeenCalledWith(recording));
	});
});
