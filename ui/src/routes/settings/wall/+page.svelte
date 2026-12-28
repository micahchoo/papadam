<script lang="ts">
	import { resolve } from '$app/paths';
	import { page } from '$app/state';
	import QrCode from '#lib/components/QrCode.svelte';
	import * as m from '#lib/i18n/messages.js';
	import { uiConfig } from '#lib/stores.ts';
	import { wifiCode } from '#lib/wifi-code.ts';

	/** Only in the memory of this page */
	let wifi = $state('');
	let password = $state('');
	const address = $derived(`${page.url.origin}${resolve('')}`);
	const field = 'mt-1 block w-full border border-gray-400 bg-white px-3 py-2.5';
</script>

<svelte:head><title>{m.wall_title()}</title></svelte:head>

<div class="mx-auto max-w-3xl px-4 py-6 font-body">
	<div class="mb-8 print:hidden">
		<a href={resolve('settings')} class="text-sm underline">&larr; {m.nav_settings()}</a>

		<h1 class="mb-3 mt-2 font-heading text-4xl font-black tracking-tight">{m.wall_title()}</h1>

		<p class="mb-4">{m.wall_note()}</p>
		<div class="grid gap-4 sm:grid-cols-2">
			<label>
				{m.wall_wifi()}<input bind:value={wifi} maxlength="32" autocomplete="off" class={field} />
			</label>
			<label>
				{m.wall_password()}<input
					bind:value={password}
					maxlength="63"
					autocomplete="off"
					class={field}
				/>
			</label>
		</div>
		<button class="mt-4 bg-brand-primary px-6 py-3 text-white" onclick={() => window.print()}>
			{m.labels_print()}
		</button>
	</div>
	<div class="border-2 border-gray-900 bg-white p-6 text-center text-black">
		{#if $uiConfig?.brand_name}<p class="mb-6 font-heading text-4xl font-black">
				{$uiConfig.brand_name}
			</p>{/if}
		<div class="flex flex-wrap justify-center gap-10">
			{#if wifi}
				<section class="flex w-60 flex-col items-center">
					<h2 class="mb-2 font-heading text-2xl font-bold">1. {m.wall_join()}</h2>
					<QrCode text={wifiCode(wifi, password)} label={m.wall_join()} />
					<p class="mt-2 break-all text-xl font-bold">{wifi}</p>
					{#if password}<p class="break-all text-xl">{password}</p>{/if}
				</section>
			{/if}
			<section class="flex w-60 flex-col items-center">
				<h2 class="mb-2 font-heading text-2xl font-bold">{wifi ? '2. ' : ''}{m.wall_open()}</h2>
				<QrCode text={address} label={m.wall_open()} />
				<p class="mt-2 break-all text-xl font-bold">{address}</p>
			</section>
		</div>
	</div>
</div>
