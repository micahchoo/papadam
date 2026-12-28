<script lang="ts">
	import { resolve } from '$app/paths';
	import { page } from '$app/state';
	import * as m from '#lib/i18n/messages.js';
	import { countNews, waiting } from '#lib/news.ts';
	import { sharedPhone } from '#lib/shared-phone.ts';
	import { isAuthenticated, uiConfig } from '#lib/stores.ts';

	/** Not ready: nobody knows yet who this is, and a wrong name or place would flash */
	const { ready = true }: { ready?: boolean } = $props();

	$effect(() => {
		// The news page counts by itself
		const counts = page.url.pathname !== resolve('news');
		if ($isAuthenticated && counts) void countNews();
	});
	const wait = $derived($isAuthenticated ? $waiting : 0);

	const ICONS = {
		home: 'M4 11l8-7 8 7v9h-5v-6H9v6H4z',
		explore: 'M11 4a7 7 0 1 0 0 14 7 7 0 0 0 0-14zM16 16l5 5',
		record: 'M12 5a7 7 0 1 0 0 14 7 7 0 0 0 0-14z',
		news: 'M4 5h16v11H9l-5 4z',
		me: 'M12 4a4 4 0 1 0 0 8 4 4 0 0 0 0-8zM4 21c0-5 4-7 8-7s8 2 8 7'
	};
	type Place = { icon: keyof typeof ICONS; to: string; name: string; also?: string[] };

	/** A recording that starts on the page of a collection belongs there */
	const here = $derived(
		/^\/groups\/(\d+)/.exec(page.url.pathname.slice(resolve('').length - 1))?.[1]
	);

	// Never more than five: docs/architecture/places.md
	const places = $derived<Place[]>([
		{ icon: 'home', to: resolve(''), name: m.nav_home() },
		{
			icon: 'explore',
			to: resolve('search'),
			name: m.nav_explore(),
			also: [resolve('groups'), resolve('exhibits')]
		},
		...($isAuthenticated
			? [
					{
						icon: 'record' as const,
						to: resolve(`record${here ? `?in=${here}` : ''}`),
						name: m.nav_record()
					},
					{
						icon: 'news' as const,
						to: resolve('news'),
						name: wait ? m.nav_with_count({ name: m.nav_news(), count: wait }) : m.nav_news()
					},
					{
						icon: 'me' as const,
						to: resolve('me'),
						name: m.nav_me(),
						also: [resolve('settings'), resolve('annotations')]
					}
				]
			: [{ icon: 'me' as const, to: resolve('auth/login'), name: m.nav_login() }])
	]);
	const isHere = (place: Place): boolean => {
		const now = page.url.pathname;
		if (place.icon === 'home') return now === place.to;
		return [place.to.split('?')[0], ...(place.also ?? [])].some(
			(at) => now === at || now.startsWith(`${at}/`)
		);
	};
</script>

<header class="sticky top-0 z-40 border-b border-line bg-surface font-body">
	<div class="mx-auto flex max-w-6xl items-center justify-between gap-4 px-4 py-2">
		<a href={resolve('')} class="flex min-h-11 min-w-0 flex-1 items-center gap-2">
			{#if $uiConfig?.brand_logo_url}
				<img src={$uiConfig.brand_logo_url} alt="" class="h-8" />
			{/if}
			<span class="truncate text-lg font-bold text-brand-primary">
				{ready ? $uiConfig?.brand_name || 'Papad.alt' : ''}
			</span>
		</a>
		{#if $sharedPhone && $isAuthenticated}
			<a href={resolve('auth/logout')} class="btn shrink-0">{m.shared_change()}</a>
		{/if}
		<!-- On a phone the places are at the thumb -->
		<nav
			aria-label={m.nav_places()}
			class="fixed inset-x-0 bottom-0 z-40 flex h-16 justify-around border-t border-line bg-surface md:static md:h-auto md:gap-1 md:border-0"
		>
			{#each ready ? places : [] as place (place.icon)}
				{const active = $derived(isHere(place))}
				<a
					href={place.to}
					aria-current={active ? 'page' : undefined}
					class={[
						'relative flex min-w-0 flex-1 flex-col items-center justify-center gap-0.5 px-0.5 text-xs md:flex-none md:flex-row md:gap-2 md:rounded-full md:px-4 md:py-2 md:text-base',
						active
							? 'font-bold text-brand-primary md:bg-gray-100'
							: 'text-gray-600 md:hover:bg-gray-100'
					]}
				>
					<svg
						viewBox="0 0 24 24"
						class={['h-6 w-6 shrink-0', place.icon === 'record' && 'h-7 w-7 text-red-700']}
						fill={place.icon === 'record' ? 'currentColor' : 'none'}
						stroke="currentColor"
						stroke-width="2"
						stroke-linecap="round"
						stroke-linejoin="round"
						aria-hidden="true"
					>
						<path d={ICONS[place.icon]} />
					</svg>
					<span class="max-w-full truncate">{place.name}</span>
				</a>
			{/each}
		</nav>
	</div>
</header>
