import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/svelte';
import { get } from 'svelte/store';

const api = vi.hoisted(() => ({
	list: vi.fn(),
	create: vi.fn(),
	remove: vi.fn(),
	restore: vi.fn(),
	done: vi.fn(),
	notDone: vi.fn()
}));
const things = vi.hoisted(() => ({ ofRecording: vi.fn() }));
vi.mock('#lib/api.ts', () => ({ toDos: api, things }));

import * as m from '#lib/i18n/messages.js';
import { undoOffer } from '#lib/undo.ts';
import PageOfRecording from '../../../tests/mocks/PageOfRecording.svelte';
import ToDoList from './ToDoList.svelte';

const item = (uuid: string, more = {}) => ({
	uuid,
	kind: 'promise',
	text: `Promise ${uuid}`,
	who: '',
	due: null,
	place: '',
	picture: '',
	voice: '',
	is_public: true,
	recording: null,
	recording_name: '',
	at: null,
	created_at: '2026-01-01T00:00:00Z',
	by: 'asha',
	done_at: null,
	done_by: '',
	done_text: '',
	done_picture: '',
	may_change: true,
	...more
});

beforeEach(() => {
	vi.resetAllMocks();
	undoOffer.set(null);
	api.list.mockResolvedValue({ data: [item('a')] });
});

describe('what is to be done', () => {
	it('says which promise is late, and never that of a done one', async () => {
		api.list.mockResolvedValue({
			data: [
				item('old', { due: '2020-01-31' }),
				item('far', { due: '2999-01-31' }),
				item('kept', { due: '2020-01-31', done_at: '2020-01-20T10:00:00Z', done_by: 'ravi' })
			]
		});
		render(ToDoList, { groupId: 1, mayAdd: false });
		await screen.findByText('Promise old');
		expect(screen.getAllByText(/^Late since/)).toHaveLength(1);
		expect(screen.getByText(m.todo_done_list({ count: '1' }))).toBeInTheDocument();
	});

	it('moves to the done ones with the words of who solved it', async () => {
		api.done.mockResolvedValue({
			data: item('a', { done_at: '2026-02-01T00:00:00Z', done_text: 'New pump' })
		});
		render(ToDoList, { groupId: 1, mayAdd: true });
		await fireEvent.click(await screen.findByRole('button', { name: /It is done/ }));
		await fireEvent.input(screen.getByLabelText(m.todo_done_how()), {
			target: { value: ' New pump ' }
		});
		await fireEvent.click(screen.getByRole('button', { name: /It is done/ }));
		expect(await screen.findByText('New pump')).toBeInTheDocument();
		expect(api.done).toHaveBeenCalledWith('a', { text: 'New pump', done_picture: undefined });
		expect(screen.getByText(m.todo_none_open())).toBeInTheDocument();
	});

	it('keeps the moment at which the promise was made, also when the sound plays on', async () => {
		api.list.mockResolvedValue({ data: [] });
		api.create.mockResolvedValue({ data: item('new') });
		let second = 62;
		render(ToDoList, { groupId: 1, mayAdd: true, recording: 'r', now: () => second });
		await fireEvent.click(screen.getByRole('button', { name: /Write down a promise/ }));
		second = 99;
		await fireEvent.input(screen.getByLabelText(m.todo_promise_text()), {
			target: { value: 'Repair the road' }
		});
		await fireEvent.click(screen.getByRole('button', { name: m.edit_save() }));
		expect(await screen.findByText('Promise new')).toBeInTheDocument();
		expect(api.create).toHaveBeenCalledWith(
			1,
			expect.objectContaining({ at: 62, recording: 'r', text: 'Repair the road' })
		);
	});

	it('keeps the words when saving fails', async () => {
		api.create.mockRejectedValue(new Error('offline'));
		render(ToDoList, { groupId: 1, mayAdd: true });
		await fireEvent.click(await screen.findByRole('button', { name: /Report a problem/ }));
		const words = screen.getByLabelText(m.todo_problem_text());
		await fireEvent.input(words, { target: { value: 'The well is dry' } });
		await fireEvent.click(screen.getByRole('button', { name: m.edit_save() }));
		expect(await screen.findByRole('alert')).toBeInTheDocument();
		expect(words).toHaveValue('The well is dry');
	});

	it('keeps the words, and asks nothing again, when the recording changes meanwhile', async () => {
		things.ofRecording.mockResolvedValue({ data: [] });
		const recording = (uuid: string) => ({ recording: { uuid, group: { id: 1 } } });
		const { rerender } = render(PageOfRecording, recording('r'));
		await fireEvent.click(await screen.findByRole('button', { name: /It is done/ }));
		await fireEvent.input(screen.getByLabelText(m.todo_done_how()), {
			target: { value: 'New pump' }
		});
		await rerender(recording('r'));
		await new Promise((done) => setTimeout(done));
		expect(screen.getByLabelText(m.todo_done_how())).toHaveValue('New pump');
		expect(api.list).toHaveBeenCalledOnce();
		expect(things.ofRecording).toHaveBeenCalledOnce();

		await rerender(recording('other'));
		await waitFor(() => expect(api.list).toHaveBeenLastCalledWith(1, 'other'));
		expect(things.ofRecording).toHaveBeenLastCalledWith('other');
	});

	it('gives a deleted one back', async () => {
		api.remove.mockResolvedValue({});
		render(ToDoList, { groupId: 1, mayAdd: true });
		await fireEvent.click(await screen.findByRole('button', { name: m.delete_confirm() }));
		await waitFor(() => expect(screen.queryByText('Promise a')).not.toBeInTheDocument());
		await get(undoOffer)?.undo();
		expect(api.restore).toHaveBeenCalledWith('a');
		expect(await screen.findByText('Promise a')).toBeInTheDocument();
	});

	it('gives a visitor nothing to press, and says when it could not load', async () => {
		const { unmount } = render(ToDoList, { groupId: 1, mayAdd: false });
		await screen.findByText('Promise a');
		expect(screen.queryByRole('button')).not.toBeInTheDocument();
		unmount();
		api.list.mockRejectedValueOnce(new Error('x'));
		render(ToDoList, { groupId: 1, mayAdd: false });
		await fireEvent.click(await screen.findByRole('button', { name: m.activity_again() }));
		expect(await screen.findByText('Promise a')).toBeInTheDocument();
	});
});
