<script lang="ts">
	import { onMount } from 'svelte';
	import { resolve } from '$app/paths';
	import { numbers } from '#lib/api.ts';
	import { numbersPage } from '#lib/numbers.ts';
	import { uiConfig } from '#lib/stores.ts';
	import LinkToShare from './LinkToShare.svelte';
	import * as m from '#lib/i18n/messages.js';

	let link = $state('');
	let loaded = $state(false);
	let busy = $state(false);
	let failed = $state(false);

	const text = $derived(m.nums_share_text({ name: $uiConfig?.brand_name ?? '' }));

	async function run(action: () => Promise<{ data: { token: string | null } }>): Promise<void> {
		busy = true;
		failed = false;
		try {
			const { token } = (await action()).data;
			const site = window.location.origin + resolve('');
			link = token === null ? '' : numbersPage(site, token, await numbers.server());
			loaded = true;
		} catch {
			failed = true;
		} finally {
			busy = false;
		}
	}
	onMount(() => void run(numbers.link));
</script>

<details class="card mb-8 p-5">
	<summary class="cursor-pointer text-lg font-semibold">{m.nums_share_title()}</summary>
	<p class="my-3">{m.nums_share_what()}</p>
	{#if link}
		<LinkToShare
			{link}
			label={text}
			title={text}
			{text}
			{busy}
			onstop={() => void run(numbers.stopLink)}
		/>
	{:else if loaded}
		<button disabled={busy} onclick={() => void run(numbers.makeLink)} class="btn">
			{m.nums_make_link()}
		</button>
	{/if}
	{#if failed}<p role="alert" class="mt-2 text-red-700">{m.members_error()}</p>{/if}
</details>
