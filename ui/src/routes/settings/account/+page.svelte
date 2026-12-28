<script lang="ts">
	import { onMount } from 'svelte';
	import { goto } from '$app/navigation';
	import { resolve } from '$app/paths';
	import { auth, clearSession, fieldError, isAxiosError, startSession } from '#lib/api.ts';
	import { currentUser } from '#lib/stores.ts';
	import HelloPanel from '#lib/components/HelloPanel.svelte';
	import SharedPhone from '#lib/components/SharedPhone.svelte';
	import * as m from '#lib/i18n/messages.js';

	type Part = 'profile' | 'username' | 'password' | 'delete';

	let firstName = $state('');
	let lastName = $state('');
	let email = $state('');
	let username = $state('');
	let newPassword = $state('');
	/** One "current password" box for each form, so that none fills another. */
	let current = $state<Record<Part, string>>({
		profile: '',
		username: '',
		password: '',
		delete: ''
	});
	let busy = $state<Part | null>(null);
	let done = $state<{ part: Part; text: string } | null>(null);
	let failed = $state<{ part: Part; text: string } | null>(null);
	let deleting = $state(false);

	const emailChanged = $derived($currentUser !== null && email !== $currentUser.email);

	onMount(async () => {
		const me = $currentUser;
		if (!me) {
			await goto(resolve('auth/login'));
			return;
		}
		firstName = me.first_name;
		lastName = me.last_name;
		email = me.email;
	});

	function explain(err: unknown): string {
		if (fieldError(err, 'current_password')) return m.account_wrong_password();
		if (isAxiosError(err)) {
			const alone = (err.response?.data as { only_keeper_of?: string[] } | undefined)
				?.only_keeper_of;
			if (alone) return m.account_delete_blocked({ names: alone.join(', ') });
		}

		return (
			fieldError(err, 'new_password') ??
			fieldError(err, 'username') ??
			fieldError(err, 'email') ??
			m.error_generic()
		);
	}

	async function run(part: Part, action: () => Promise<string>): Promise<void> {
		busy = part;
		done = failed = null;
		try {
			const text = await action();
			done = { part, text };
			current[part] = '';
		} catch (err: unknown) {
			failed = { part, text: explain(err) };
		} finally {
			busy = null;
		}
	}

	const saveProfile = () =>
		run('profile', async () => {
			const { data } = await auth.updateMe({
				first_name: firstName,
				last_name: lastName,
				...(emailChanged && { email, current_password: current.profile })
			});
			currentUser.set(data);
			return m.account_saved();
		});

	const saveUsername = () =>
		run('username', async () => {
			await auth.setUsername(username, current.username);
			currentUser.set((await auth.me()).data);
			username = '';
			return m.account_saved();
		});

	const savePassword = () =>
		run('password', async () => {
			await auth.setPassword(newPassword, current.password);
			// The change ended this session too
			if ($currentUser) currentUser.set(await startSession($currentUser.username, newPassword));
			newPassword = '';
			return m.account_password_changed();
		});

	const deleteAccount = () =>
		run('delete', async () => {
			await auth.deleteMe(current.delete);
			await clearSession();
			currentUser.set(null);
			await goto(resolve(''));
			return '';
		});
</script>

{#snippet result(part: Part)}
	{#if failed?.part === part}
		<p role="alert" class="mb-3 text-red-700">{failed.text}</p>
	{:else if done?.part === part}
		<p role="status" class="mb-3 text-green-700">{done.text}</p>
	{/if}
{/snippet}

{#snippet passwordNow(part: Part)}
	<label for="current-{part}">{m.account_current_password()}</label>
	<input
		id="current-{part}"
		type="password"
		autocomplete="current-password"
		required
		bind:value={current[part]}
		class="mb-3 mt-1 w-full border border-gray-300 bg-white px-3 py-2.5 focus:outline-none focus:ring-2 focus:ring-brand-accent"
	/>
{/snippet}

{#if $currentUser}
	<div class="mx-auto max-w-xl px-4 py-6 font-body">
		<h1 class="font-heading text-4xl font-black tracking-tight">{m.account_title()}</h1>

		<p class="mt-2 text-gray-700">
			{m.account_username_line({ username: $currentUser.username })}
		</p>

		<form
			class="mt-8 border-t-2 border-gray-900 pt-5"
			onsubmit={(e) => {
				e.preventDefault();
				void saveProfile();
			}}
		>
			<h2 class="mb-4 font-heading text-2xl font-bold">{m.account_profile()}</h2>
			<label for="first">{m.account_first_name()}</label>
			<input
				id="first"
				autocomplete="given-name"
				bind:value={firstName}
				class="mb-3 mt-1 w-full border border-gray-300 bg-white px-3 py-2.5 focus:outline-none focus:ring-2 focus:ring-brand-accent"
			/>
			<label for="last">{m.account_last_name()}</label>
			<input
				id="last"
				autocomplete="family-name"
				bind:value={lastName}
				class="mb-3 mt-1 w-full border border-gray-300 bg-white px-3 py-2.5 focus:outline-none focus:ring-2 focus:ring-brand-accent"
			/>
			<label for="mail">{m.account_email()}</label>
			<input
				id="mail"
				type="email"
				autocomplete="email"
				bind:value={email}
				aria-describedby="mail-note"
				class="mb-3 mt-1 w-full border border-gray-300 bg-white px-3 py-2.5 focus:outline-none focus:ring-2 focus:ring-brand-accent"
			/>
			<p id="mail-note" class="mb-3 text-sm text-gray-600">{m.account_reset_note()}</p>
			{#if emailChanged}
				<p class="mb-1 text-sm">{m.account_email_needs_password()}</p>
				{@render passwordNow('profile')}
			{/if}
			{@render result('profile')}
			<button
				type="submit"
				disabled={busy !== null}
				class="border border-gray-900 px-5 py-2.5 hover:bg-gray-900 hover:text-white disabled:opacity-50"
			>
				{busy === 'profile' ? m.account_saving() : m.account_save()}
			</button>
		</form>

		<HelloPanel />
		<section class="mt-10 border-t-2 border-gray-900 pt-5">
			<h2 class="mb-2 font-heading text-2xl font-bold">{m.card_title()}</h2>
			<p class="mb-3 text-gray-700">{m.card_note()}</p>
			<a
				href={resolve('settings/card')}
				class="inline-block border border-gray-900 px-5 py-2.5 hover:bg-gray-900 hover:text-white"
			>
				{m.card_title()}
			</a>
		</section>
		<SharedPhone />
		<p class="mt-4">
			<a href={resolve('settings/phone')} class="underline">
				{m.phone_title()}: {m.phone_large()}, {m.phone_low()}
			</a>
		</p>

		<form
			class="mt-10 border-t-2 border-gray-900 pt-5"
			onsubmit={(e) => {
				e.preventDefault();
				void saveUsername();
			}}
		>
			<h2 class="mb-4 font-heading text-2xl font-bold">{m.account_username()}</h2>
			<label for="username">{m.account_new_username()}</label>
			<input
				id="username"
				autocomplete="username"
				required
				bind:value={username}
				class="mb-3 mt-1 w-full border border-gray-300 bg-white px-3 py-2.5 focus:outline-none focus:ring-2 focus:ring-brand-accent"
			/>
			{@render passwordNow('username')}
			{@render result('username')}
			<button
				type="submit"
				disabled={busy !== null}
				class="border border-gray-900 px-5 py-2.5 hover:bg-gray-900 hover:text-white disabled:opacity-50"
			>
				{m.account_username_change()}
			</button>
		</form>

		<form
			class="mt-10 border-t-2 border-gray-900 pt-5"
			onsubmit={(e) => {
				e.preventDefault();
				void savePassword();
			}}
		>
			<h2 class="mb-4 font-heading text-2xl font-bold">{m.account_password()}</h2>
			{@render passwordNow('password')}
			<label for="new-password">{m.account_new_password()}</label>
			<input
				id="new-password"
				type="password"
				autocomplete="new-password"
				required
				bind:value={newPassword}
				class="mb-3 mt-1 w-full border border-gray-300 bg-white px-3 py-2.5 focus:outline-none focus:ring-2 focus:ring-brand-accent"
			/>
			<p class="mb-3 text-sm text-gray-600">{m.account_password_note()}</p>
			{@render result('password')}
			<button
				type="submit"
				disabled={busy !== null}
				class="border border-gray-900 px-5 py-2.5 hover:bg-gray-900 hover:text-white disabled:opacity-50"
			>
				{m.account_password_change()}
			</button>
		</form>

		<form
			class="mt-10 border-t-2 border-gray-900 pt-5"
			onsubmit={(e) => {
				e.preventDefault();
				void deleteAccount();
			}}
		>
			<h2 class="mb-2 font-heading text-2xl font-bold">{m.account_delete()}</h2>
			<p class="mb-4 text-gray-700">{m.account_delete_note()}</p>
			{#if deleting}
				{@render passwordNow('delete')}
				{@render result('delete')}
				<div class="flex gap-3">
					<button
						type="submit"
						disabled={busy !== null}
						class="bg-red-700 px-5 py-2.5 text-white hover:bg-red-800 disabled:opacity-50"
					>
						{m.account_delete_confirm()}
					</button>
					<button
						type="button"
						onclick={() => (deleting = false)}
						class="border border-gray-900 px-5 py-2.5 hover:bg-gray-900 hover:text-white disabled:opacity-50"
					>
						{m.members_cancel()}
					</button>
				</div>
			{:else}
				<button
					type="button"
					onclick={() => (deleting = true)}
					class="border border-red-700 px-5 py-2.5 text-red-700 hover:bg-red-50"
				>
					{m.account_delete_start()}
				</button>
			{/if}
		</form>
	</div>
{/if}
