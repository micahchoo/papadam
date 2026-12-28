<script lang="ts">
	import { onMount } from 'svelte';
	import { goto } from '$app/navigation';
	import { resolve } from '$app/paths';
	import { isAxiosError, loseSession, startCardSession } from '#lib/api.ts';
	import * as m from '#lib/i18n/messages.js';
	import { forgetPerson } from '#lib/shared-phone.ts';
	import { currentUser } from '#lib/stores.ts';

	let problem = $state<'' | 'ended' | 'offline'>('');
	let secret = '';

	async function open(): Promise<void> {
		problem = '';
		try {
			// Whoever used this phone before is done now. What they keep is erased when the
			// card is of somebody else.
			await forgetPerson(loseSession);
			currentUser.set(await startCardSession(secret));
			await goto(resolve(''));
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
		<a href={resolve('auth/login')} class="btn btn-main mt-4 block text-center">
			{m.login_title()}
		</a>
	{:else if problem}
		<p role="alert">{m.login_offline()}</p>
		<button class="btn btn-main mt-4 w-full" onclick={() => void open()}>
			{m.activity_again()}
		</button>
	{:else}
		<p role="status">{m.login_busy()}</p>
	{/if}
</div>
