/**
 * Unit tests for NavBar.svelte
 *
 * Verifies navigation link rendering, auth-dependent visibility,
 * exhibit feature gating, annotations link gating, and brand text display.
 */

import { vi, describe, it, expect, beforeEach } from 'vitest';
import { render, screen } from '@testing-library/svelte';

// Mocks define writables inside their factories so vi.mock hoisting doesn't hit TDZ.
vi.mock('$app/stores', async () => {
	const { writable } = await import('svelte/store');
	return { page: writable({ url: new URL('http://localhost/') }) };
});

vi.mock('$lib/i18n/messages', () => ({
	nav_home: () => 'Home',
	nav_search: () => 'Search',
	nav_menu: () => 'Menu',
	nav_with_count: ({ name, count }: { name: string; count: number }) => `${name} (${count})`,
	news_title: () => 'For you',
	nav_collections: () => 'Collections',
	nav_annotations: () => 'Annotations',
	nav_exhibits: () => 'Exhibits',
	nav_settings: () => 'Settings',
	nav_account: () => 'Account',
	nav_logout: () => 'Logout',
	nav_login: () => 'Login'
}));

vi.mock('$lib/stores', async () => {
	const { writable } = await import('svelte/store');
	return {
		isAuthenticated: writable(false),
		uiConfig: writable<{ brand_name?: string; brand_logo_url?: string } | null>(null),
		exhibitEnabled: writable(true)
	};
});

vi.mock('$lib/news', async () => {
	const { writable } = await import('svelte/store');
	return { waiting: writable(0), countNews: vi.fn() };
});

import { waiting } from '$lib/news';
import { page } from '$app/stores';
import { isAuthenticated, uiConfig, exhibitEnabled } from '$lib/stores';
import type { Writable } from 'svelte/store';
import NavBar from './NavBar.svelte';

// Aliases retype the mocked stores as Writable so tests can call .set() without per-call casts.
const mockPage = page as unknown as Writable<{ url: URL }>;
const mockIsAuthenticated = isAuthenticated as unknown as Writable<boolean>;
const mockUiConfig = uiConfig as unknown as Writable<{
	brand_name?: string;
	brand_logo_url?: string;
} | null>;
const mockExhibitEnabled = exhibitEnabled as unknown as Writable<boolean>;

describe('NavBar', () => {
	beforeEach(() => {
		mockPage.set({ url: new URL('http://localhost/') });
		mockIsAuthenticated.set(false);
		mockUiConfig.set(null);
		mockExhibitEnabled.set(true);
	});

	// ── Navigation links ─────────────────────────────────────────────────────

	it('renders Home and Collections links for all users', () => {
		render(NavBar);
		expect(screen.getByText('Home')).toBeInTheDocument();
		expect(screen.getByText('Collections')).toBeInTheDocument();
	});

	it('renders Exhibits link when exhibit feature is enabled', () => {
		mockExhibitEnabled.set(true);
		render(NavBar);
		expect(screen.getByText('Exhibits')).toBeInTheDocument();
	});

	it('hides Exhibits link when exhibit feature is disabled', () => {
		mockExhibitEnabled.set(false);
		render(NavBar);
		expect(screen.queryByText('Exhibits')).not.toBeInTheDocument();
	});

	// ── Annotations link (auth-gated) ───────────────────────────────────────

	it('shows Annotations link when user is authenticated', () => {
		mockIsAuthenticated.set(true);
		render(NavBar);
		expect(screen.getByText('Annotations')).toBeInTheDocument();
	});

	it('hides Annotations link when user is not authenticated', () => {
		mockIsAuthenticated.set(false);
		render(NavBar);
		expect(screen.queryByText('Annotations')).not.toBeInTheDocument();
	});

	// ── Auth-dependent items ─────────────────────────────────────────────────

	it('shows Login link when user is not authenticated', () => {
		mockIsAuthenticated.set(false);
		render(NavBar);
		expect(screen.getByText('Login')).toBeInTheDocument();
		expect(screen.queryByText('Settings')).not.toBeInTheDocument();
		expect(screen.queryByText('Logout')).not.toBeInTheDocument();
	});

	it('shows Settings and Logout links for authenticated user', () => {
		mockIsAuthenticated.set(true);
		render(NavBar);
		expect(screen.getByText('Settings')).toBeInTheDocument();
		expect(screen.getByText('Logout')).toBeInTheDocument();
		expect(screen.queryByText('Login')).not.toBeInTheDocument();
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
		const heading = screen.getByRole('heading', { level: 1 });
		expect(heading).toBeInTheDocument();
	});

	it('shows how much waits, also while the menu is closed on a phone', () => {
		(isAuthenticated as unknown as Writable<boolean>).set(true);
		waiting.set(3);
		render(NavBar);
		expect(screen.getByRole('button', { name: 'Menu (3)' })).toBeInTheDocument();
		expect(screen.getByRole('link', { name: 'For you (3)' })).toHaveAttribute('href', '/news');
	});

	it('shows a visitor no number of the person before', () => {
		(isAuthenticated as unknown as Writable<boolean>).set(false);
		waiting.set(3);
		render(NavBar);
		expect(screen.getByRole('button', { name: 'Menu' })).toBeInTheDocument();
	});
});
