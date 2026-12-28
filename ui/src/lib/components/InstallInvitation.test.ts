import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/svelte';
import { tick } from 'svelte';
import { invitation, watchInstall } from '#lib/install.ts';
import InstallInvitation from './InstallInvitation.svelte';

const canInstall = (outcome: string) =>
	Object.assign(new Event('beforeinstallprompt', { cancelable: true }), {
		prompt: vi.fn(() => Promise.resolve()),
		userChoice: Promise.resolve({ outcome })
	});

beforeEach(() => {
	localStorage.clear();
	invitation.set(null);
});

describe('InstallInvitation', () => {
	it('says nothing when the browser cannot install', () => {
		render(InstallInvitation);
		expect(screen.queryByRole('button')).toBeNull();
	});

	it('asks the browser, and goes away', async () => {
		watchInstall();
		render(InstallInvitation);
		const event = canInstall('accepted');
		window.dispatchEvent(event);
		await tick();
		await fireEvent.click(screen.getAllByRole('button')[0]!);
		expect(event.prompt).toHaveBeenCalledOnce();
		await vi.waitFor(() => expect(screen.queryByRole('button')).toBeNull());
	});

	it('a no is a no, also on the next visit', async () => {
		watchInstall();
		render(InstallInvitation);
		window.dispatchEvent(canInstall('dismissed'));
		await tick();
		await fireEvent.click(screen.getAllByRole('button')[1]!);
		expect(screen.queryByRole('button')).toBeNull();
		const listen = vi.spyOn(window, 'addEventListener');
		watchInstall();
		expect(listen).not.toHaveBeenCalled();
	});
});
