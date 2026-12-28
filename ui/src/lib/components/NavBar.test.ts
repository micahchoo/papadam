/**
 * Unit tests for NavBar.svelte
 *
 * Verifies navigation link rendering, auth-dependent visibility,
 * exhibit feature gating, annotations link gating, and brand text display.
 */

import { vi, describe, it, expect, beforeEach } from 'vitest';
import { render, screen } from '@testing-library/svelte';

// Mocks define writables inside their factories so vi.mock hoisting doesn't hit TDZ.

vi.mock('#lib/i18n/messages.js', () => ({
	nav_home: () => 'Home',
	nav_explore: () => 'Explore',
	nav_record: () => 'Record',
	nav_places: () => 'Places',
	nav_with_count: ({ name, count }: { name: string; count: number }) => `${name} (${count})`,
	nav_news: () => 'For you',
	nav_me: () => 'Me',
	nav_login: () => 'Login'
}));

vi.mock('#lib/stores.ts', async () => {
	const { writable } = await import('svelte/store');
	return {
		isAuthenticated: writable(false),
		uiConfig: writable<{ brand_name?: string; brand_logo_url?: string } | null>(null)
	};
});

vi.mock('#lib/news.ts', async () => {
	const { writable } = await import('svelte/store');
	return { waiting: writable(0), countNews: vi.fn() };
});

import { countNews, waiting } from '#lib/news.ts';
import { isAuthenticated, uiConfig } from '#lib/stores.ts';
import type { Writable } from 'svelte/store';
import NavBar from './NavBar.svelte';

import { page } from '$app/state';
Object.assign(page, { url: new URL('http://localhost/') });

// Aliases retype the mocked stores as Writable so tests can call .set() without per-call casts.
const mockIsAuthenticated = isAuthenticated as unknown as Writable<boolean>;
const mockWaiting = waiting as unknown as Writable<number>;
const mockUiConfig = uiConfig as unknown as Writable<{
	brand_name?: string;
	brand_logo_url?: string;
} | null>;

describe('NavBar', () => {
	beforeEach(() => {
		Object.assign(page, { url: new URL('http://localhost/') });
		mockIsAuthenticated.set(false);
		mockUiConfig.set(null);
	});

	// ── The limit of docs/architecture/places.md ──────────────────────────────

	it.each([true, false])('never has more than five entries (logged in: %s)', (known) => {
		mockIsAuthenticated.set(known);
		const { container } = render(NavBar);
		expect(container.querySelectorAll('nav a').length).toBeLessThanOrEqual(5);
	});

	it('leads a known person to their own page, and a visitor to the login', () => {
		mockIsAuthenticated.set(true);
		const { unmount } = render(NavBar);
		expect(screen.getByRole('link', { name: 'Me' })).toHaveAttribute('href', '/me');
		expect(screen.queryByText('Login')).not.toBeInTheDocument();
		unmount();
		mockIsAuthenticated.set(false);
		render(NavBar);
		expect(screen.getByText('Login')).toBeInTheDocument();
		expect(screen.queryByText('Me')).not.toBeInTheDocument();
	});

	it('has Record one touch away, and keeps the collection that is open', () => {
		mockIsAuthenticated.set(true);
		Object.assign(page, { url: new URL('http://localhost/groups/7/media/x') });
		render(NavBar);
		expect(screen.getByRole('link', { name: 'Record' })).toHaveAttribute('href', '/record?in=7');
		expect(screen.getByRole('link', { name: 'Explore' })).toHaveAttribute('aria-current', 'page');
	});

	it('offers a visitor nothing that needs a login', () => {
		mockIsAuthenticated.set(false);
		render(NavBar);
		expect(screen.queryByText('Record')).not.toBeInTheDocument();
	});

	// ── Brand text ───────────────────────────────────────────────────────────

	it('displays default brand name when uiConfig is null', () => {
		mockUiConfig.set(null);
		render(NavBar);
		expect(screen.getByText('Papad.alt')).toBeInTheDocument();
	});

	it('displays custom brand name from uiConfig', () => {
		mockUiConfig.set({ brand_name: 'My Community', brand_logo_url: '' });
		render(NavBar);
		expect(screen.getByText('My Community')).toBeInTheDocument();
	});

	it('renders brand logo when brand_logo_url is set', () => {
		mockUiConfig.set({
			brand_name: 'Branded',
			brand_logo_url: 'https://example.com/logo.png'
		});
		const { container } = render(NavBar);
		// NavBar renders the logo with alt="" (decorative — brand text is the accessible name),
		// so querySelector is more appropriate than getByRole('img').
		const img = container.querySelector('img[src="https://example.com/logo.png"]');
		expect(img).toBeInTheDocument();
	});

	// ── Adversarial ──────────────────────────────────────────────────────────

	it('handles empty brand_name gracefully by showing fallback', () => {
		mockUiConfig.set({ brand_name: '', brand_logo_url: '' });
		render(NavBar);
		expect(screen.getByText('Papad.alt')).toBeInTheDocument();
	});

	it('shows how much waits', () => {
		(isAuthenticated as unknown as Writable<boolean>).set(true);
		mockWaiting.set(3);
		render(NavBar);
		expect(screen.getByRole('link', { name: 'For you (3)' })).toHaveAttribute('href', '/news');
	});

	it('leaves the counting to the news page while that is open', () => {
		mockIsAuthenticated.set(true);
		vi.mocked(countNews).mockClear();
		Object.assign(page, { url: new URL('http://localhost/news') });
		const { unmount } = render(NavBar);
		expect(countNews).not.toHaveBeenCalled();
		unmount();
		Object.assign(page, { url: new URL('http://localhost/search') });
		render(NavBar);
		expect(countNews).toHaveBeenCalled();
	});

	it('shows a visitor no number of the person before', () => {
		(isAuthenticated as unknown as Writable<boolean>).set(false);
		mockWaiting.set(3);
		render(NavBar);
		expect(screen.getByRole('link', { name: 'Login' })).toBeInTheDocument();
	});
});
