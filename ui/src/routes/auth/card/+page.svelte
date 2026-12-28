<script lang="ts">
	import { onMount } from 'svelte';
	import { goto } from '$app/navigation';
	import { resolve } from '$app/paths';
	import { isAxiosError, startCardSession } from '#lib/api.ts';
	import * as m from '#lib/i18n/messages.js';
	import { forgetPerson } from '#lib/shared-phone.ts';
	import { currentUser } from '#lib/stores.ts';

	let problem = $state<'' | 'ended' | 'offline'>('');
	let secret = '';

	async function open(): Promise<void> {
		problem = '';
		try {
			// Whoever used this phone before is done now
			await forgetPerson();
			currentUser.set(await startCardSession(secret));
			await goto(resolve('groups'));
		} catch (err) {
			problem = isAxiosError(err) && err.response?.status === 404 ? 'ended' : 'offline';
		}
	}

	onMount(() => {
		secret = window.location.hash.slice(1);
		// Else the way back, and the list of visited pages, would hold the key
		history.replaceState(history.state, '', window.location.pathname);
		void open();
	});
</script>

<div class="mx-auto max-w-md px-4 py-12 font-body text-lg">
	{#if problem === 'ended'}
		<p role="alert">{m.card_ended()}</p>
		<a
			href={resolve('auth/login')}
			class="mt-4 block bg-brand-primary px-6 py-4 text-center text-white"
		>
			{m.login_title()}
		</a>
	{:else if problem}
		<p role="alert">{m.login_offline()}</p>
		<button class="mt-4 w-full bg-brand-primary px-6 py-4 text-white" onclick={() => void open()}>
			{m.activity_again()}
		</button>
	{:else}
		<p role="status">{m.login_busy()}</p>
	{/if}
</div>
