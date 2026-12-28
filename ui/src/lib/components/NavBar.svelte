<script lang="ts">
	import { resolve } from '$app/paths';
	import { page } from '$app/state';
	import * as m from '#lib/i18n/messages.js';
	import { countNews, waiting } from '#lib/news.ts';
	import { sharedPhone } from '#lib/shared-phone.ts';
	import { isAuthenticated, uiConfig, exhibitEnabled } from '#lib/stores.ts';

	let open = $state(false);
	// A chosen page closes the menu
	$effect(() => {
		void page.url.pathname;
		open = false;
		if ($isAuthenticated) void countNews();
	});
	const wait = $derived($isAuthenticated ? $waiting : 0);

	function navClass(path: string, exact = false): string {
		const active = exact
			? page.url.pathname === path
			: page.url.pathname === path || page.url.pathname.startsWith(path + '/');
		return `font-body text-sm tracking-wide hover:underline underline-offset-4${active ? ' underline font-semibold' : ''}`;
	}
</script>

<nav
	class="sticky top-0 z-50 border-b-2 border-gray-900"
	style="background-color: var(--brand-primary, #1e3a5f);"
>
	<div class="mx-auto flex max-w-6xl flex-wrap items-center justify-between px-4 py-3">
		<!-- Brand / Masthead -->
		<a href={resolve('')} class="flex min-w-0 flex-1 items-center gap-2 text-white">
			{#if $uiConfig?.brand_logo_url}
				<img src={$uiConfig.brand_logo_url} alt="" class="h-8" />
			{/if}
			<h1 class="truncate font-heading text-2xl font-black tracking-tight text-white">
				{$uiConfig?.brand_name ?? 'Papad.alt'}
			</h1>
		</a>

		<!-- Navigation links -->
		{#if $sharedPhone && $isAuthenticated}
			<a
				href={resolve('auth/logout')}
				class="mx-2 shrink-0 border-2 border-white px-3 py-2 font-body text-sm font-bold text-white"
			>
				{m.shared_change()}
			</a>
		{/if}
		<button
			class="border border-white px-3 py-2 font-body text-sm text-white md:hidden"
			aria-expanded={open}
			aria-controls="nav-links"
			onclick={() => (open = !open)}
		>
			{wait ? m.nav_with_count({ name: m.nav_menu(), count: wait }) : m.nav_menu()}
		</button>
		<div
			id="nav-links"
			class="{open
				? 'flex'
				: 'hidden'} w-full flex-col items-start gap-4 pb-2 pt-4 text-white md:flex md:w-auto md:flex-row md:items-center md:p-0"
		>
			<a href={resolve('')} class={navClass(resolve(''), true)}>{m.nav_home()}</a>
			<a href={resolve('groups')} class={navClass(resolve('groups'))}>{m.nav_collections()}</a>
			<a href={resolve('search')} class={navClass(resolve('search'))}>{m.nav_search()}</a>
			{#if $isAuthenticated}
				<a href={resolve('news')} class={navClass(resolve('news'))}>
					{wait ? m.nav_with_count({ name: m.news_title(), count: wait }) : m.news_title()}
				</a>
				<a href={resolve('annotations')} class={navClass(resolve('annotations'))}>
					{m.nav_annotations()}
				</a>
			{/if}
			{#if $exhibitEnabled}
				<a href={resolve('exhibits')} class={navClass(resolve('exhibits'))}>{m.nav_exhibits()}</a>
			{/if}
			{#if $isAuthenticated}
				<a href={resolve('settings')} class={navClass(resolve('settings'), true)}>
					{m.nav_settings()}
				</a>
				<a href={resolve('settings/account')} class={navClass(resolve('settings/account'), true)}>
					{m.nav_account()}
				</a>
				<a href={resolve('auth/logout')} class={navClass(resolve('auth/logout'), true)}>
					{m.nav_logout()}
				</a>
			{:else}
				<a href={resolve('auth/login')} class={navClass(resolve('auth/login'), true)}>
					{m.nav_login()}
				</a>
			{/if}
		</div>
	</div>
</nav>
