import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/svelte';

const api = vi.hoisted(() => ({
	archive: { convert: vi.fn(), get: vi.fn() },
	events: { jobStatus: vi.fn() }
}));
vi.mock('#lib/api.ts', () => api);

import ConvertAgain from './ConvertAgain.svelte';

const ondone = vi.fn();
const press = () => fireEvent.click(screen.getByRole('button'));

beforeEach(() => {
	vi.resetAllMocks();
	api.archive.convert.mockResolvedValue({ data: { job_id: 'j1' } });
	render(ConvertAgain, { uuid: 'r1', ondone });
});

describe('ConvertAgain', () => {
	it('hands over the new recording when the work is finished', async () => {
		const ready = { uuid: 'r1', stream_url: '/s.m3u8' };
		api.events.jobStatus.mockResolvedValue({ data: { status: 'complete' } });
		api.archive.get.mockResolvedValue({ data: ready });
		await press();
		await waitFor(() => expect(ondone).toHaveBeenCalledWith(ready));
	});

	it('cannot be pressed twice while it works', async () => {
		api.events.jobStatus.mockResolvedValue({ data: { status: 'in_progress' } });
		await press();
		await waitFor(() => expect(api.events.jobStatus).toHaveBeenCalled());
		expect(screen.queryByRole('button')).toBeNull();
	});

	it.each(['failed', 'not_found'])('offers it again when the job is %s', async (status) => {
		api.events.jobStatus.mockResolvedValue({ data: { status } });
		await press();
		expect(await screen.findByRole('button')).toBeInTheDocument();
		expect(ondone).not.toHaveBeenCalled();
	});

	it('offers it again when the server refuses', async () => {
		api.archive.convert.mockRejectedValue(new Error('409'));
		await press();
		expect(await screen.findByRole('button')).toBeInTheDocument();
	});
});
