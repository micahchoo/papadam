import { defineConfig } from 'vitest/config';
import { svelte } from '@sveltejs/vite-plugin-svelte';

export default defineConfig({
	plugins: [svelte()],
	test: {
		environment: 'jsdom',
		globals: true,
		setupFiles: ['./tests/setup.ts'],
		include: ['src/**/*.{test,spec}.ts'],
		coverage: {
			provider: 'v8',
			reporter: ['text', 'json', 'html'],
			include: ['src/lib/**'],
			exclude: [
				// Generated Paraglide runtime — not source code
				'src/lib/i18n/**',
				// Svelte UI components — covered by Playwright E2E, not Vitest
				'src/lib/components/**',
			],
			thresholds: {
				lines: 80,
				functions: 80,
				branches: 80 // raised from 70 — aligned with line/function gates
			}
		}
	},
	resolve: {
		conditions: ['browser'],
		alias: {
			'$app/env': '/tests/mocks/app/env.ts',
			'$app/manifest': '/tests/mocks/app/manifest.ts',
			'$app/state': '/tests/mocks/app/state.svelte.ts',
			'$app/navigation': '/tests/mocks/app/navigation.ts',
			'$app/paths': '/tests/mocks/app/paths.ts'
		}
	}
});
