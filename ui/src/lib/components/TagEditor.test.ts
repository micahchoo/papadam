import { describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/svelte';

const { list } = vi.hoisted(() => ({ list: vi.fn() }));
vi.mock('#lib/api.ts', () => ({ tags: { list } }));

import TagEditor from './TagEditor.svelte';

const rain = { id: 3, name: 'rain', count: 1 };
const show = (props: object) => {
	const onadd = vi.fn().mockResolvedValue(undefined);
	const onremove = vi.fn().mockResolvedValue(undefined);
	render(TagEditor, { tags: [rain], canEdit: true, onadd, onremove, ...props });
	return { onadd, onremove };
};

async function type(name: string) {
	await fireEvent.click(screen.getByText('Add tag'));
	await fireEvent.input(screen.getByLabelText('Tag'), { target: { value: name } });
	await fireEvent.click(screen.getByText('Add'));
}

describe('TagEditor', () => {
	it('adds a new tag even when the suggestions do not load', async () => {
		list.mockRejectedValue(new Error('offline'));
		const { onadd } = show({});
		await type('  harvest ');
		expect(onadd).toHaveBeenCalledWith('harvest');
	});

	it('does not send an empty tag', async () => {
		list.mockResolvedValue({ data: [] });
		const { onadd } = show({});
		await type('   ');
		expect(onadd).not.toHaveBeenCalled();
	});

	it('says so when the server refuses', async () => {
		show({ onremove: vi.fn().mockRejectedValue(new Error('403')) });
		await fireEvent.click(screen.getByLabelText('Remove tag rain'));
		expect(await screen.findByRole('alert')).toBeInTheDocument();
		expect(screen.getByText('rain')).toBeInTheDocument();
	});

	it('shows a reader the tags and no controls', () => {
		show({ canEdit: false });
		expect(screen.getByText('rain')).toBeInTheDocument();
		expect(screen.queryByRole('button')).toBeNull();
	});
});
