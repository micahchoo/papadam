<script lang="ts">
	import { page } from '$app/state';
	import { resolve } from '$app/paths';
	import { auth, fieldError } from '#lib/api.ts';
	import * as m from '#lib/i18n/messages.js';

	// The emailed link ends in #<uid>/<token>. A fragment never reaches a server log.
	const [uid = '', token = ''] = page.url.hash.slice(1).split('/');
	let password = $state('');
	let error = $state('');
	let badLink = $state(!uid || !token);
	let saving = $state(false);
	let done = $state(false);

	async function save(): Promise<void> {
		saving = true;
		error = '';
		try {
			await auth.confirmPasswordReset(uid, token, password);
			done = true;
		} catch (err: unknown) {
			badLink = Boolean(fieldError(err, 'token') ?? fieldError(err, 'uid'));
			error = fieldError(err, 'new_password') ?? m.error_generic();
		} finally {
			saving = false;
		}
	}
</script>

<div class="flex min-h-[70vh] items-center justify-center px-4">
	<div class="w-full max-w-sm bg-white p-8 font-body shadow-md">
		<h1 class="mb-4 font-heading text-2xl font-bold">{m.reset_title()}</h1>
		{#if done}
			<p role="status" class="mb-4">{m.reset_done()}</p>
			<a href={resolve('auth/login')} class="underline">{m.reset_login()}</a>
		{:else if badLink}
			<p role="alert" class="mb-4">{m.reset_bad_link()}</p>

			<a href={resolve('auth/forgot-password')} class="underline">{m.reset_new_link()}</a>
		{:else}
			<form
				onsubmit={(e) => {
					e.preventDefault();
					void save();
				}}
			>
				<label for="password">{m.reset_password()}</label>
				<input
					id="password"
					type="password"
					autocomplete="new-password"
					required
					bind:value={password}
					class="mb-4 mt-1 w-full border border-gray-300 px-4 py-3 text-base focus:outline-none focus:ring-2 focus:ring-brand-accent"
				/>
				{#if error}<p role="alert" class="mb-4 text-red-700">{error}</p>{/if}
				<button
					type="submit"
					disabled={saving}
					class="w-full bg-brand-primary px-4 py-3 text-white hover:opacity-90 disabled:opacity-50"
				>
					{saving ? m.reset_saving() : m.reset_save()}
				</button>
			</form>
		{/if}
	</div>
</div>
