import adapter from '@sveltejs/adapter-static';
import { sveltekit } from '@sveltejs/kit/vite';
import { paraglideVitePlugin } from '@inlang/paraglide-js';
import { defineConfig } from 'vite';

// Dev proxy target: reads VITE_API_URL from the environment (set in .env.local
// from .env.example). Falls back to the standard Django dev port.
// In production this file is not used — nginx/Caddy handles routing.
const API_TARGET = process.env['VITE_API_URL'] ?? 'http://localhost:8000';
const PROXY_OPTS = { target: API_TARGET, changeOrigin: true };

export default defineConfig({
	plugins: [
		sveltekit({
			adapter: adapter({ fallback: 'index.html' }),
			// The layout does it, in the way that old phones accept
			serviceWorker: { register: false },
			paths: {
				// The service worker gives one saved page for every address
				relative: false,
				base: /** @type {`/${string}` | ''} */ (process.env['VITE_BASE_PATH'] || '')
			}
		}),

		// Reads messages/{locale}.json, writes the runtime. language.ts chooses the language.
		paraglideVitePlugin({
			project: './project.inlang',
			outdir: './src/lib/i18n',
			// The same as in the "i18n" script: both write into this folder
			outputStructure: 'locale-modules',
			strategy: ['globalVariable', 'baseLocale']
		})
	],
	// Old phones are the phones of our people. Newer defaults of Vite leave them out.
	build: { target: ['es2020', 'chrome87', 'edge88', 'firefox78', 'safari14'] },
	server: {
		proxy: {
			'/api': PROXY_OPTS,
			// Only the API parts of /auth. /auth/login and its siblings are pages of the SPA.
			'/auth/jwt': PROXY_OPTS,
			'/auth/users': PROXY_OPTS,
			'/healthcheck': PROXY_OPTS,
			'/config.json': PROXY_OPTS
		}
	}
});
