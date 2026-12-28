// papadam/ui — ESLint config
//
// Layers. Each may import from those before it, never from those after it:
//   lib/i18n → lib/*.ts → components/primitives → components → routes

import tsParser from '@typescript-eslint/parser';
import tsPlugin from '@typescript-eslint/eslint-plugin';
import sveltePlugin from 'eslint-plugin-svelte';
import svelteParser from 'svelte-eslint-parser';

const ROUTES = '**/routes/**';
/** @param {string[]} files @param {string[]} later */
const mayNotImport = (files, later) => ({
	files,
	ignores: ['**/*.test.ts'],
	rules: {
		'no-restricted-imports': [
			'error',
			{
				patterns: [
					{ group: later, message: 'This is a later layer. See the top of eslint.config.js.' }
				]
			}
		]
	}
});

export default [
	// ── Ignored paths ─────────────────────────────────────────────────────────
	{
		ignores: [
			'.svelte-kit/**',
			'build/**',
			'coverage/**',
			'src/lib/i18n/**',
			// Built by its own rules, outside tsconfig.json
			'src/service-worker.ts',
			'vitest.config.ts',
			'playwright.config.ts',
			'node_modules/**'
		]
	},

	// ── TypeScript + Svelte base ──────────────────────────────────────────────
	{
		files: ['**/*.ts', '**/*.svelte'],
		plugins: {
			'@typescript-eslint': tsPlugin,
			svelte: sveltePlugin
		},
		languageOptions: {
			parser: tsParser,
			parserOptions: {
				project: './tsconfig.json',
				extraFileExtensions: ['.svelte']
			}
		},
		rules: {
			// TypeScript: explicit types
			'@typescript-eslint/no-explicit-any': 'error',
			'@typescript-eslint/no-unused-vars': ['error', { argsIgnorePattern: '^_' }],
			'@typescript-eslint/consistent-type-imports': 'error',

			// TypeScript: unsafe `any` propagation (requires project: tsconfig.json)
			'@typescript-eslint/no-unsafe-assignment': 'error',
			'@typescript-eslint/no-unsafe-call': 'error',
			'@typescript-eslint/no-unsafe-member-access': 'error',
			'@typescript-eslint/no-unsafe-return': 'error',
			'@typescript-eslint/no-unsafe-argument': 'error',

			// Async / Promise safety
			'@typescript-eslint/no-floating-promises': 'error',
			'@typescript-eslint/no-misused-promises': 'error',
			'@typescript-eslint/prefer-promise-reject-errors': 'error',
			// return await in try-catch preserves the error stack inside the catch block
			'@typescript-eslint/return-await': ['error', 'in-try-catch'],

			// Exhaustiveness — switch on a discriminated union must handle every member
			'@typescript-eslint/switch-exhaustiveness-check': 'error',

			// Throw only Error instances — catch variables are always Error, not unknown
			'@typescript-eslint/only-throw-error': 'error',

			// Type quality
			'@typescript-eslint/no-redundant-type-constituents': 'error',
			'@typescript-eslint/prefer-optional-chain': 'error',
			'@typescript-eslint/no-non-null-assertion': 'error',
			'@typescript-eslint/no-unnecessary-type-assertion': 'error',
			'@typescript-eslint/prefer-nullish-coalescing': [
				'error',
				{ ignorePrimitives: { string: true, boolean: true, number: true } }
			],

			// Warn: useful signal but can fire on imperfect third-party types
			'@typescript-eslint/no-unnecessary-condition': 'warn',

			// No console.log in source (use structured logger)
			'no-console': ['error', { allow: ['warn', 'error'] }]
		}
	},

	// ── Svelte files ──────────────────────────────────────────────────────────
	{
		files: ['**/*.svelte'],
		languageOptions: {
			parser: svelteParser,
			parserOptions: { parser: tsParser }
		},
		rules: {
			...sveltePlugin.configs.recommended.rules,
			// Accessibility rules — enforced, not warned
			'svelte/valid-compile': 'error',
			// {@html} is always passed through DOMPurify.sanitize() before rendering
			'svelte/no-at-html-tags': 'warn'
		}
	},

	// ── Layers ────────────────────────────────────────────────────────────────
	mayNotImport(['src/lib/*.ts'], ['**/components/**', ROUTES]),
	mayNotImport(['src/lib/components/primitives/**'], ['**/components/*.*', '../*.*', ROUTES]),
	mayNotImport(['src/lib/components/*'], [ROUTES]),

	// ── Files that use DOMPurify.sanitize() before every {@html} ─────────────
	// The content IS sanitized; the rule cannot detect the sanitize() call so
	// we disable it per-file. Inline HTML comment directives are ignored by
	// eslint-plugin-svelte ≥ 2.46 for this rule.
	{
		files: [
			'src/lib/components/AnnotationViewer.svelte',
			// All group and exhibit routes use DOMPurify.sanitize() before every {@html}.
			// The SvelteKit [param] folder names contain brackets that glob treats as
			// character classes, so we match the whole subtree instead of specific files.
			'src/routes/exhibits/**/*.svelte',
			'src/routes/groups/**/*.svelte'
		],
		rules: {
			'svelte/no-at-html-tags': 'off'
		}
	},

	// ── Test files ────────────────────────────────────────────────────────────
	{
		files: ['**/*.test.ts', '**/*.spec.ts', 'tests/**'],
		rules: {
			'no-console': 'off',
			// Tests mock library boundaries with `any` — relax propagation rules consistently
			'@typescript-eslint/no-explicit-any': 'off',
			'@typescript-eslint/no-unsafe-assignment': 'off',
			'@typescript-eslint/no-unsafe-call': 'off',
			'@typescript-eslint/no-unsafe-member-access': 'off',
			'@typescript-eslint/no-unsafe-return': 'off',
			'@typescript-eslint/no-unsafe-argument': 'off',
			'@typescript-eslint/no-floating-promises': 'off',
			'@typescript-eslint/no-misused-promises': 'off',
			'@typescript-eslint/no-non-null-assertion': 'off',
			'@typescript-eslint/no-unnecessary-type-assertion': 'off',
			'@typescript-eslint/no-unnecessary-condition': 'off',
			'@typescript-eslint/prefer-nullish-coalescing': 'off',
			'@typescript-eslint/return-await': 'off'
		}
	}
];
