<script lang="ts">
	import { goto } from '$app/navigation';
	import { resolve } from '$app/paths';
	import { page } from '$app/state';
	import { nextPage, withNext } from '#lib/next.ts';
	import axios from 'axios';
	import { needsCode, startSession } from '#lib/api.ts';
	import CardScanner from '#lib/components/CardScanner.svelte';
	import * as m from '#lib/i18n/messages.js';
	import { keptWaits } from '#lib/kept-lock.ts';
	import { currentUser } from '#lib/stores.ts';

	let username = $state('');
	let password = $state('');
	/** Asked for only when the account has a safer login */
	let askCode = $state(false);
	let code = $state('');
	let error = $state('');
	let loading = $state(false);

	async function handleLogin() {
		if (!username || !password) {
			error = m.login_required();
			return;
		}
		loading = true;
		error = '';
		try {
			currentUser.set(await startSession(username, password, code));
			await goto(nextPage(page.url));
		} catch (err: unknown) {
			if (needsCode(err)) {
				if (askCode && code) error = m.login_code_wrong();
				askCode = true;
				code = '';
			} else if (axios.isAxiosError(err)) {
				if (!err.response) {
					error = m.login_offline();
				} else {
					error = err.response.status === 401 ? m.login_wrong() : m.join_failed();
				}
			} else {
				error = m.join_failed();
			}
		} finally {
			loading = false;
		}
	}
</script>

<div class="flex min-h-[70vh] items-center justify-center px-4 py-6">
	<div class="card w-full max-w-sm p-6">
		<h1 class="mb-6 text-center text-2xl font-bold text-gray-700">{m.login_title()}</h1>

		{#await keptWaits().catch(() => false) then waits}
			{#if waits}<p class="mb-4">{m.login_kept_waits()}</p>{/if}
		{/await}

		{#if error}
			<p role="alert" class="mb-4 rounded bg-red-100 px-3 py-2 text-sm text-red-700">{error}</p>
		{/if}

		<div class="mb-6">
			<CardScanner onsecret={(secret: string) => void goto(resolve(`auth/card#${secret}`))} />
		</div>

		<form
			onsubmit={(e) => {
				e.preventDefault();
				void handleLogin();
			}}
		>
			<label class="mb-1 block text-sm font-medium text-gray-600" for="username">
				{m.login_username()}
			</label>
			<input
				id="username"
				type="text"
				bind:value={username}
				autocomplete="username"
				autocapitalize="none"
				class="field mb-4 w-full"
			/>

			<label class="mb-1 block text-sm font-medium text-gray-600" for="password">
				{m.login_password()}
			</label>
			<input
				id="password"
				type="password"
				bind:value={password}
				autocomplete="current-password"
				class="field mb-6 w-full"
			/>

			{#if askCode}
				<label class="mb-1 block" for="code">{m.login_code()}</label>
				<!-- svelte-ignore a11y_autofocus (the person has just asked to log in) -->
				<input
					id="code"
					bind:value={code}
					required
					autofocus
					autocomplete="one-time-code"
					autocapitalize="none"
					aria-describedby="code-how"
					class="field w-full"
				/>
				<p id="code-how" class="mb-6 mt-1 text-gray-600">{m.login_code_how()}</p>
			{/if}

			<button type="submit" disabled={loading} class="btn btn-main w-full">
				{loading ? m.login_busy() : m.login_title()}
			</button>
		</form>

		<p class="mt-4 text-center text-sm">
			<a href={resolve('auth/forgot-password')} class="text-blue-600 hover:underline">
				{m.login_forgot()}
			</a>
		</p>
		<p class="mt-2 text-center text-sm text-gray-500">
			{m.login_no_account()}
			<a
				href={withNext(resolve('auth/register'), nextPage(page.url))}
				class="text-blue-600 hover:underline"
			>
				{m.login_register()}
			</a>
		</p>
	</div>
</div>
