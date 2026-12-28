import adapter from '@sveltejs/adapter-static';
import { sveltekit } from '@sveltejs/kit/vite';
import { paraglideVitePlugin } from '@inlang/paraglide-js';
import { fileURLToPath } from 'node:url';
import { defineConfig } from 'vite';
import { PLAYER, SENTENCES } from './src/lib/late-scripts.ts';

// Dev proxy target: reads VITE_API_URL from the environment (set in .env.local
// from .env.example). Falls back to the standard Django dev port.
// In production this file is not used — nginx/Caddy handles routing.
const API_TARGET = process.env['VITE_API_URL'] ?? 'http://localhost:8000';
const PROXY_OPTS = { target: API_TARGET, changeOrigin: true };

// A build writes the texts for itself, one module for each text, so that a page
// carries only its own. Not in the folder of the dev server and the tests: they
// want one module for each language, and cannot read the other form.
const TEXTS_OF_BUILD = fileURLToPath(new URL('.svelte-kit/i18n', import.meta.url));

// SvelteKit names a script by its hash alone. The service worker must know these.
/** @type {import('vite').Plugin} */
const nameLateScripts = {
	name: 'name-late-scripts',
	applyToEnvironment: ({ name }) => name === 'client',
	outputOptions(options) {
		const names = options.chunkFileNames;
		if (typeof names !== 'function') throw new Error('SvelteKit names its scripts in a new way');
		return {
			...options,
			chunkFileNames: (chunk) =>
				chunk.name === PLAYER || chunk.name.startsWith(`${SENTENCES}-`)
					? names(chunk).replace('[hash]', `${chunk.name}.[hash]`)
					: names(chunk)
		};
	}
};

export default defineConfig(({ command }) => ({
	plugins: [
		nameLateScripts,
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
			outdir: command === 'build' ? TEXTS_OF_BUILD : './src/lib/i18n',
			strategy: ['globalVariable', 'baseLocale']
		})
	],
	resolve: { alias: command === 'build' ? { '#lib/i18n': TEXTS_OF_BUILD } : {} },
	// Old phones are the phones of our people. Newer defaults of Vite leave them out.
	build: {
		target: ['es2020', 'chrome87', 'edge88', 'firefox78', 'safari14'],
		rolldownOptions: {
			output: {
				// The texts that pages share go in one file. Else they become some 50 small
				// files, and to ask for those takes longer than the smaller size saves.
				codeSplitting: {
					groups: [
						{ name: 'texts', test: /virtual:paraglide/, minShareCount: 2 },
						{ name: PLAYER, test: /node_modules\/hls\.js\// },
						{
							name: (id) => `${SENTENCES}-${id.split('/').pop()?.replace('.json', '')}`,
							test: /\/messages\/[\w-]+\.json$/
						}
					]
				}
			}
		}
	},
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
}));
