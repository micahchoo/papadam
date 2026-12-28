import { describe, expect, it } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/svelte';
import * as m from '#lib/i18n/messages.js';
import TrimChoice from './TrimChoice.svelte';

function show() {
	const player = document.createElement('video');
	render(TrimChoice, { props: { player, part: { start: null, end: null } } });
	const press = async (name: string, at: number): Promise<void> => {
		player.currentTime = at;
		await fireEvent.click(screen.getByRole('button', { name }));
	};
	return { press };
}
const keeps = (start: string, end: string): RegExp =>
	new RegExp(m.trim_keeps({ start, end }).replace(/[.*+?^${}()|[\]\\]/g, '\\$&'));

describe('TrimChoice', () => {
	it('keeps the part between the two places', async () => {
		const { press } = show();
		await press(m.trim_start(), 2.5);
		expect(screen.getByRole('status')).toHaveTextContent(keeps('0:02.5', m.trim_the_end()));
		await press(m.trim_end(), 65);
		expect(screen.getByRole('status')).toHaveTextContent(keeps('0:02.5', '1:05.0'));
	});

	it('never gives an end before the start', async () => {
		const { press } = show();
		await press(m.trim_start(), 10);
		await press(m.trim_end(), 4);
		expect(screen.getByRole('status')).toHaveTextContent(keeps('0:00.0', '0:04.0'));
	});

	it('can take the cut back', async () => {
		const { press } = show();
		await press(m.trim_start(), 2);
		await fireEvent.click(screen.getByRole('button', { name: m.trim_undo() }));
		expect(screen.queryByRole('status')).toBeNull();
	});
});
