<script lang="ts">
	import { dev } from '$app/env';
	import '../app.css';
	import { onMount } from 'svelte';
	import type { Snippet } from 'svelte';
	import * as m from '#lib/i18n/messages.js';
	import { language } from '#lib/language.ts';
	import LanguageChoice from '#lib/components/LanguageChoice.svelte';
	import NavBar from '#lib/components/NavBar.svelte';
	import OutboxBar from '#lib/components/OutboxBar.svelte';
	import UndoBar from '#lib/components/UndoBar.svelte';
	import BottomPlayer from '#lib/components/BottomPlayer.svelte';
	import { watchInstall } from '#lib/install.ts';
	import { start } from '#lib/start.ts';
	import { currentUser } from '#lib/stores.ts';
	import { resolve } from '$app/paths';
	import { shareLogin } from '#lib/outbox.ts';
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
		void shareLogin();
		await start();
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
		<NavBar ready={layoutReady} />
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

	<footer
		class="w-full border-t border-line bg-surface px-6 pb-28 pt-8 text-gray-600 md:pb-10 print:hidden"
	>
		<LanguageChoice />
		<p class="mx-auto mb-4 max-w-6xl font-body">
			<a
				href={resolve('settings/phone')}
				class="inline-block py-2 text-base text-gray-800 underline"
			>
				{m.phone_title()}: {m.phone_large()}, {m.phone_low()}, {m.test_title()}
			</a>
		</p>
		<p class="mx-auto max-w-6xl font-body text-sm">
			{m.foot_made({ maker: 'Aruvu Collaboratory LLP', base: 'Janastu Servelots' })}
			<a href="mailto:wellbeing@aruvu.org" class="underline">wellbeing@aruvu.org</a>
			· <a href="https://aruvu.org" class="underline">aruvu.org</a>
			· <a href="https://github.com/Aruvu-collab" class="underline">GitHub</a>
			· <a href="https://instagram.com/aruvu" class="underline">Instagram</a>
		</p>
	</footer>
{/key}
<!-- Outside the key: another language must not stop the sound -->
<BottomPlayer />
