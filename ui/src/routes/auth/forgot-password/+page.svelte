<script lang="ts">
	import { resolve } from '$app/paths';
	import { auth } from '#lib/api.ts';
	import { getConfig } from '#lib/config.ts';
	import * as m from '#lib/i18n/messages.js';

	const { canEmail } = getConfig();
	let email = $state('');
	let sentTo = $state('');
	let error = $state('');
	let sending = $state(false);

	async function send(): Promise<void> {
		sending = true;
		error = '';
		try {
			await auth.requestPasswordReset(email);
			sentTo = email;
		} catch {
			error = m.forgot_failed();
		} finally {
			sending = false;
		}
	}
</script>

<div class="flex min-h-[70vh] items-center justify-center px-4">
	<div class="w-full max-w-sm bg-white p-8 font-body shadow-md">
		<h1 class="mb-4 font-heading text-2xl font-bold">{m.forgot_title()}</h1>
		{#if !canEmail}
			<p>{m.forgot_no_email()}</p>
		{:else if sentTo}
			<p role="status">{m.forgot_sent({ email: sentTo })}</p>
		{:else}
			<p class="mb-4 text-gray-700">{m.forgot_intro()}</p>
			<form
				onsubmit={(e) => {
					e.preventDefault();
					void send();
				}}
			>
				<label for="email">{m.forgot_email()}</label>
				<input
					id="email"
					type="email"
					autocomplete="email"
					required
					bind:value={email}
					class="mb-4 mt-1 w-full border border-gray-300 px-4 py-3 text-base focus:outline-none focus:ring-2 focus:ring-brand-accent"
				/>
				{#if error}<p role="alert" class="mb-4 text-red-700">{error}</p>{/if}
				<button
					type="submit"
					disabled={sending}
					class="w-full bg-brand-primary px-4 py-3 text-white hover:opacity-90 disabled:opacity-50"
				>
					{sending ? m.forgot_sending() : m.forgot_send()}
				</button>
			</form>
		{/if}

		<p class="mt-6">
			<a href={resolve('auth/login')} class="underline">{m.forgot_back()}</a>
		</p>
	</div>
</div>
