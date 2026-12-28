<script lang="ts">
	import { dev } from '$app/env';
	import '../app.css';
	import { onMount } from 'svelte';
	import type { Snippet } from 'svelte';
	import * as m from '#lib/i18n/messages.js';
	import { language, siteLanguage } from '#lib/language.ts';
	import LanguageChoice from '#lib/components/LanguageChoice.svelte';
	import NavBar from '#lib/components/NavBar.svelte';
	import OutboxBar from '#lib/components/OutboxBar.svelte';
	import UndoBar from '#lib/components/UndoBar.svelte';
	import { loadConfig, loadUIConfig } from '#lib/config.ts';
	import BottomPlayer from '#lib/components/BottomPlayer.svelte';
	import { watchInstall } from '#lib/install.ts';
	import { currentUser, uiConfig } from '#lib/stores.ts';
	import { auth } from '#lib/api.ts';
	import { resolve } from '$app/paths';
	import { saveTokens } from '#lib/outbox.ts';
	import { large } from '#lib/this-phone.ts';
	import { watchQuiet } from '#lib/shared-phone.ts';

	const { children }: { children: Snippet } = $props();
	let layoutReady = $state(false);

	// Not a "module": older phones refuse that, and it holds no import
	onMount(() => {
		if (!dev)
			void navigator.serviceWorker
				?.register(`${resolve('')}service-worker.js`)
				.catch(() => undefined);
	});
	onMount(async () => {
		await loadConfig();
		const token = localStorage.getItem('access_token');
		if (token) void saveTokens(token, localStorage.getItem('refresh_token') ?? undefined);
		// auth.me() and loadUIConfig() are independent — run concurrently
		const [, cfg] = await Promise.all([
			token
				? auth
						.me()
						.then(({ data }) => {
							currentUser.set(data);
						})
						.catch(() => {
							// No network: keep the login. A refused one is already forgotten in api.ts
						})
				: Promise.resolve(),
			loadUIConfig()
		]);
		if (cfg) {
			uiConfig.set(cfg);
			siteLanguage(cfg.language);
			const root = document.documentElement;
			root.style.setProperty('--brand-primary', cfg.primary_color);
			root.style.setProperty('--brand-accent', cfg.accent_color);
			root.style.setProperty('--font-scale', String(cfg.font_scale));
			root.dataset['profile'] = cfg.profile;
			root.dataset['colorScheme'] = cfg.color_scheme;
			if (cfg.voice_enabled) {
				root.dataset['voice'] = 'true';
			} else {
				delete root.dataset['voice'];
			}
		}
		layoutReady = true;
	});

	$effect(() => {
		document.documentElement.classList.toggle('large', $large);
	});
	onMount(watchInstall);
	onMount(() =>
		watchQuiet(
			() => $currentUser !== null,
			() => window.location.assign(resolve('auth/logout'))
		)
	);
</script>

<!-- Another language draws everything again -->
{#key $language}
	<div class="contents print:hidden">
		<NavBar />
		<UndoBar />
		{#if $currentUser}<OutboxBar />{/if}
	</div>

	<!-- Main Content -->
	<main class="min-h-screen bg-[var(--scheme-bg,#f3f4f6)]">
		{#if layoutReady}
			{@render children()}
		{:else}
			<div class="flex min-h-[60vh] items-center justify-center">
				<p class="text-sm text-gray-400">{m.activity_loading()}</p>
			</div>
		{/if}
	</main>

	<footer class="w-full bg-gray-900 p-10 text-gray-400 print:hidden">
		<LanguageChoice />
		<p class="mx-auto mb-8 max-w-6xl font-body">
			<a href={resolve('settings/phone')} class="inline-block py-2 text-base text-white underline">
				{m.phone_title()}: {m.phone_large()}, {m.phone_low()}, {m.test_title()}
			</a>
		</p>
		<div
			class="mx-auto flex max-w-6xl flex-col items-center justify-between gap-6 text-sm lg:flex-row lg:items-start"
		>
			<div class="text-center text-sm lg:text-left">
				<p class="mb-1 max-w-md">
					{m.foot_made({ maker: 'Aruvu Collaboratory LLP', base: 'Janastu Servelots' })}
				</p>
				<ul class="list-none">
					<li>
						{m.foot_email()}:
						<a href="mailto:wellbeing@aruvu.org" class="text-gray-300 hover:underline">
							wellbeing@aruvu.org
						</a>
					</li>
					<li>
						{m.foot_website()}:
						<a href="https://aruvu.org" class="text-gray-300 hover:underline">aruvu.org</a>
					</li>
				</ul>
			</div>
			<div class="text-center text-sm lg:text-right">
				<p class="mb-4">{m.foot_links()}:</p>
				<ul class="flex list-none justify-center gap-x-3 md:flex-col lg:justify-end">
					<li>
						<a
							href="https://github.com/Aruvu-collab"
							target="_blank"
							class="text-gray-300 hover:underline"
						>
							GitHub
						</a>
					</li>
					<li>
						<a
							href="https://instagram.com/aruvu"
							target="_blank"
							class="text-gray-300 hover:underline"
						>
							Instagram
						</a>
					</li>
					<li>
						<a href="https://aruvu.org" target="_blank" class="text-gray-300 hover:underline">
							{m.foot_website()}
						</a>
					</li>
				</ul>
			</div>
		</div>
		<div class="mt-6 text-center text-sm text-gray-400">
			&copy; {new Date().getFullYear()} Aruvu Collaboratory LLP
		</div>
	</footer>
{/key}
<!-- Outside the key: another language must not stop the sound -->
<BottomPlayer />
