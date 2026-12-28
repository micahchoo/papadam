<script lang="ts">
	import { onMount } from 'svelte';
	import { goto } from '$app/navigation';
	import { resolve } from '$app/paths';
	import { fieldError, me } from '#lib/api.ts';
	import type { CardState } from '#lib/api.ts';
	import { cardAddress } from '#lib/card.ts';
	import QrCode from '#lib/components/QrCode.svelte';
	import * as m from '#lib/i18n/messages.js';
	import { currentUser, dateLocale } from '#lib/stores.ts';

	let card = $state<CardState | null>(null);
	/** Only in the memory of this page */
	let secret = $state('');
	let password = $state('');
	let busy = $state(false);
	let error = $state('');

	const day = (at: string): string =>
		new Date(at).toLocaleDateString($dateLocale, { dateStyle: 'medium' });

	async function run(action: () => Promise<void>): Promise<void> {
		busy = true;
		error = '';
		try {
			await action();
			card = (await me.card()).data;
		} catch (err) {
			error = fieldError(err, 'password') ? m.account_wrong_password() : m.join_failed();
		} finally {
			busy = false;
		}
	}
	onMount(() => {
		if ($currentUser) void run(() => Promise.resolve());
		else void goto(resolve('auth/login'));
	});

	const make = () =>
		void run(async () => {
			secret = (await me.makeCard(password)).data.secret;
			password = '';
		});
	const stop = () =>
		void run(async () => {
			await me.stopCard();
			secret = '';
		});
</script>

<svelte:head><title>{m.card_title()}</title></svelte:head>

{#if $currentUser}
	<div class="mx-auto max-w-xl px-4 py-6 font-body">
		<div class="print:hidden">
			<a href={resolve('settings/account')} class="text-sm underline">
				&larr; {m.account_title()}
			</a>

			<h1 class="mt-2 font-heading text-4xl font-black tracking-tight">{m.card_title()}</h1>

			<p class="mt-2">{m.card_note()}</p>
		</div>
		{#if $currentUser.is_superuser}
			<p class="mt-4">{m.card_not_admin()}</p>
		{:else}
			{#if secret}
				<div class="mt-6 w-72 border-2 border-gray-900 bg-white p-4 text-center">
					<QrCode text={cardAddress(secret)} label={m.card_title()} />
					<p class="mt-2 break-words font-heading text-2xl font-bold">{$currentUser.username}</p>
				</div>
				<div class="print:hidden">
					<p role="status" class="mt-4 font-bold">{m.card_once()}</p>
					<button
						class="mt-3 bg-brand-primary px-6 py-3 text-lg text-white"
						onclick={() => window.print()}
					>
						{m.card_print()}
					</button>
				</div>
			{/if}
			<div class="print:hidden">
				<p class="mt-4 border-l-4 border-gray-900 pl-3">{m.card_like_key()}</p>
				{#if card?.exists && card.created_at}
					<p class="mt-4">
						{m.card_exists({ date: day(card.created_at) })}
						{#if card.used_at}{m.card_used({ date: day(card.used_at) })}{/if}
					</p>
					<button disabled={busy} class="py-2 text-red-700 underline" onclick={stop}>
						{m.card_stop()}
					</button>
				{/if}
				{#if card && !secret}
					<form
						class="mt-6"
						onsubmit={(e: SubmitEvent) => {
							e.preventDefault();
							make();
						}}
					>
						<label class="block">
							{m.account_current_password()}
							<input
								type="password"
								autocomplete="current-password"
								required
								bind:value={password}
								class="mt-1 block w-full border border-gray-300 bg-white px-3 py-2.5"
							/>
						</label>
						<button
							disabled={busy}
							class="mt-3 border border-gray-900 px-5 py-3 disabled:opacity-50"
						>
							{card.exists ? m.card_new() : m.card_make()}
						</button>
					</form>
				{/if}
				{#if error}<p role="alert" class="mt-3 text-red-700">{error}</p>{/if}
			</div>
		{/if}
	</div>
{/if}
