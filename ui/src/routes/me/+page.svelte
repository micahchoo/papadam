<script lang="ts">
	import { onMount } from 'svelte';
	import { resolve } from '$app/paths';
	import { numbers } from '#lib/api.ts';
	import * as m from '#lib/i18n/messages.js';
	import { currentUser, uiConfig } from '#lib/stores.ts';

	/** Few people help other archives, so the others do not see it */
	let helps = $state(false);
	onMount(async () => {
		if ($currentUser === null) return;
		try {
			helps = (await numbers.helped()).data.length > 0;
		} catch {
			// The page works without it
		}
	});

	const places = $derived([
		{ to: resolve('search?favourite=1'), name: m.favourite_title() },
		{ to: resolve('lists'), name: m.lists_title() },
		{ to: resolve('annotations'), name: m.me_notes() },
		{ to: resolve('me/files'), name: m.files_title() },
		{ to: resolve('settings/account'), name: m.account_title() },
		{ to: resolve('settings/phone'), name: m.phone_title() },
		...(helps ? [{ to: resolve('me/helped'), name: m.nums_helped() }] : []),
		...($currentUser?.is_superuser || $uiConfig?.may_change
			? [{ to: resolve('settings'), name: m.me_archive() }]
			: []),
		{ to: resolve('auth/logout'), name: m.nav_logout() }
	]);
</script>

<svelte:head><title>{m.nav_me()}</title></svelte:head>

<div class="mx-auto max-w-xl px-4 py-8 font-body">
	{#if $currentUser}
		<h1 class="break-words text-3xl font-bold">
			{$currentUser.first_name || $currentUser.username}
		</h1>
		<ul class="card mt-6 px-5">
			{#each places as place (place.to)}
				<li class="border-b border-line last:border-0">
					<a href={place.to} class="block py-4 text-lg hover:underline">{place.name}</a>
				</li>
			{/each}
		</ul>
	{:else}
		<a href={resolve('auth/login?next=/me')} class="underline">{m.nav_login()}</a>
	{/if}
</div>
