import { describe, expect, it } from 'vitest';
import { createRawSnippet } from 'svelte';
import { fireEvent, render, screen } from '@testing-library/svelte';
import * as m from '#lib/i18n/messages.js';
import HardStory from './HardStory.svelte';

const children = createRawSnippet(() => ({ render: () => '<p>the story</p>' }));

describe('HardStory', () => {
	it('holds the story back until the person chooses it', async () => {
		render(HardStory, { props: { warning: 'It tells of a death', children } });
		expect(screen.getByText('It tells of a death')).toBeInTheDocument();
		expect(screen.queryByText('the story')).toBeNull();
		await fireEvent.click(screen.getByRole('button', { name: m.warning_go_on() }));
		expect(screen.getByText('the story')).toBeInTheDocument();
	});

	it('is not in the way when there is no warning', () => {
		render(HardStory, { props: { warning: '', children } });
		expect(screen.getByText('the story')).toBeInTheDocument();
		expect(screen.queryByRole('button')).toBeNull();
	});
});
