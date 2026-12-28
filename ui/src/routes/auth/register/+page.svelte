<script lang="ts">
	import { goto } from '$app/navigation';
	import { resolve } from '$app/paths';
	import { page } from '$app/state';
	import { auth, isAxiosError, startSession } from '#lib/api.ts';
	import * as m from '#lib/i18n/messages.js';
	import { nextPage, withNext } from '#lib/next.ts';
	import { currentUser } from '#lib/stores.ts';

	let username = $state('');
	let email = $state('');
	let firstName = $state('');
	let lastName = $state('');
	let password = $state('');
	let error = $state('');
	let loading = $state(false);

	async function handleRegister() {
		if (!username || !email || !password) {
			error = m.register_required();
			return;
		}
		loading = true;
		error = '';
		try {
			await auth.register({
				username,
				email,
				password,
				first_name: firstName,
				last_name: lastName
			});
			const next = nextPage(page.url);
			try {
				currentUser.set(await startSession(username, password));
				await goto(next);
			} catch {
				// The account exists: a second try here would say that the name is taken
				await goto(withNext(resolve('auth/login'), next));
			}
		} catch (err: unknown) {
			if (isAxiosError(err)) {
				if (!err.response) {
					error = m.login_offline();
				} else {
					const data = err.response.data as Record<string, string[] | string>;
					const messages = Object.entries(data)
						.map(([k, v]) => `${k}: ${Array.isArray(v) ? v.join(', ') : v}`)
						.join('\n');
					error = messages || m.register_failed();
				}
			} else {
				error = m.register_failed();
			}
		} finally {
			loading = false;
		}
	}
</script>

<div class="flex min-h-[70vh] items-center justify-center">
	<div class="w-full max-w-sm rounded-lg bg-white p-8 shadow-md">
		<h1 class="mb-6 text-center text-2xl font-bold text-gray-700">{m.register_title()}</h1>

		{#if error}
			<p
				role="alert"
				class="mb-4 whitespace-pre-line rounded bg-red-100 px-3 py-2 text-sm text-red-700"
			>
				{error}
			</p>
		{/if}

		<form
			onsubmit={(e) => {
				e.preventDefault();
				void handleRegister();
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
				class="mb-4 w-full rounded border border-gray-300 px-4 py-2 text-sm focus:outline-none focus:ring focus:ring-blue-200"
			/>

			<label class="mb-1 block text-sm font-medium text-gray-600" for="email">
				{m.register_email()}
			</label>
			<input
				id="email"
				type="email"
				bind:value={email}
				autocomplete="email"
				class="mb-4 w-full rounded border border-gray-300 px-4 py-2 text-sm focus:outline-none focus:ring focus:ring-blue-200"
			/>

			<div class="mb-4 grid grid-cols-2 gap-2">
				<div>
					<label class="mb-1 block text-sm font-medium text-gray-600" for="firstName">
						{m.register_first()}
					</label>
					<input
						id="firstName"
						type="text"
						bind:value={firstName}
						class="w-full rounded border border-gray-300 px-3 py-2 text-sm focus:outline-none focus:ring focus:ring-blue-200"
					/>
				</div>
				<div>
					<label class="mb-1 block text-sm font-medium text-gray-600" for="lastName">
						{m.register_last()}
					</label>
					<input
						id="lastName"
						type="text"
						bind:value={lastName}
						class="w-full rounded border border-gray-300 px-3 py-2 text-sm focus:outline-none focus:ring focus:ring-blue-200"
					/>
				</div>
			</div>

			<label class="mb-1 block text-sm font-medium text-gray-600" for="password">
				{m.login_password()}
			</label>
			<input
				id="password"
				type="password"
				bind:value={password}
				autocomplete="new-password"
				class="mb-6 w-full rounded border border-gray-300 px-4 py-2 text-sm focus:outline-none focus:ring focus:ring-blue-200"
			/>

			<button
				type="submit"
				disabled={loading}
				class="w-full rounded bg-brand-primary px-4 py-2 text-white hover:opacity-90 disabled:opacity-50"
			>
				{loading ? m.register_busy() : m.register_title()}
			</button>
		</form>

		<p class="mt-4 text-center text-sm text-gray-500">
			{m.register_known()}
			<a
				href={withNext(resolve('auth/login'), nextPage(page.url))}
				class="text-blue-600 hover:underline"
			>
				{m.login_title()}
			</a>
		</p>
	</div>
</div>
