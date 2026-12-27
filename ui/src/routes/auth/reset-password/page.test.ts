/** The page behind the emailed link. */

import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/svelte';
import type { Writable } from 'svelte/store';

const { confirmPasswordReset } = vi.hoisted(() => ({ confirmPasswordReset: vi.fn() }));
vi.mock('$app/stores', async () => {
	const { writable } = await import('svelte/store');
	return { page: writable({ url: new URL('http://localhost/') }) };
});
vi.mock('$lib/api', () => ({
	auth: { confirmPasswordReset },
	fieldError: (err: Record<string, string>, field: string) => err[field] ?? null
}));

import { page } from '$app/stores';
import Page from './+page.svelte';

const at = (hash: string) =>
	(page as unknown as Writable<{ url: URL }>).set({
		url: new URL(`http://localhost/auth/reset-password${hash}`)
	});

async function submit(password: string) {
	await fireEvent.input(screen.getByLabelText('New password'), { target: { value: password } });
	await fireEvent.click(screen.getByRole('button'));
}

describe('reset password page', () => {
	beforeEach(() => vi.resetAllMocks());

	it('sends the two parts of the link with the new password', async () => {
		confirmPasswordReset.mockResolvedValue({});
		at('#MTI/abc-123');
		render(Page);
		await submit('monsoon-42');
		expect(confirmPasswordReset).toHaveBeenCalledWith('MTI', 'abc-123', 'monsoon-42');
		expect(await screen.findByRole('status')).toHaveTextContent('works now');
	});

	it('offers a new link when this one is old', async () => {
		confirmPasswordReset.mockRejectedValue({ token: 'Invalid token.' });
		at('#MTI/used');
		render(Page);
		await submit('monsoon-42');
		expect(await screen.findByText('Send a new link')).toBeInTheDocument();
	});

	it('keeps the form and repeats the reason when the password is weak', async () => {
		confirmPasswordReset.mockRejectedValue({ new_password: 'Too common.' });
		at('#MTI/abc');
		render(Page);
		await submit('12345678');
		expect(await screen.findByRole('alert')).toHaveTextContent('Too common.');
		expect(screen.getByLabelText('New password')).toBeInTheDocument();
	});

	it('shows no form for a link that was cut off', () => {
		at('#MTI');
		render(Page);
		expect(screen.queryByLabelText('New password')).toBeNull();
	});
});
