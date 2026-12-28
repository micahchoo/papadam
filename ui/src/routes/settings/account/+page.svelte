<script lang="ts">
	import { onMount, untrack } from 'svelte';
	import { goto } from '$app/navigation';
	import { resolve } from '$app/paths';
	import {
		auth,
		clearSession,
		loseSession,
		fieldError,
		isAxiosError,
		needsCode,
		startSession
	} from '#lib/api.ts';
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

	onMount(() => {
		if (!$currentUser) void goto(resolve('auth/login'));
	});

	/** What the fields got from the account; it can be from the last visit, and change */
	let filled = { first_name: '', last_name: '', email: '' };
	$effect(() => {
		const me = $currentUser;
		if (!me) return;
		untrack(() => {
			// What the person typed stays
			if (firstName === filled.first_name) firstName = me.first_name;
			if (lastName === filled.last_name) lastName = me.last_name;
			if (email === filled.email) email = me.email;
		});
		filled = me;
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
			if ($currentUser)
				try {
					currentUser.set(await startSession($currentUser.username, newPassword));
				} catch (err) {
					if (!needsCode(err)) throw err;
					await loseSession();
					currentUser.set(null);
					await goto(resolve('auth/login'));
				}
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
		class="field mb-3 mt-1 w-full"
	/>
{/snippet}

{#if $currentUser}
	<div class="mx-auto max-w-xl px-4 py-6 font-body">
		<h1>{m.account_title()}</h1>
		<p class="mt-2 text-gray-700">
			{m.account_username_line({ username: $currentUser.username })}
		</p>
		<div class="tools mt-6">
			<details>
				<summary>{m.account_profile()}</summary>
				<form
					onsubmit={(e) => {
						e.preventDefault();
						void saveProfile();
					}}
				>
					<label for="first">{m.account_first_name()}</label>
					<input
						id="first"
						autocomplete="given-name"
						bind:value={firstName}
						class="field mb-3 mt-1 w-full"
					/>
					<label for="last">{m.account_last_name()}</label>
					<input
						id="last"
						autocomplete="family-name"
						bind:value={lastName}
						class="field mb-3 mt-1 w-full"
					/>
					<label for="mail">{m.account_email()}</label>
					<input
						id="mail"
						type="email"
						autocomplete="email"
						bind:value={email}
						aria-describedby="mail-note"
						class="field mb-3 mt-1 w-full"
					/>
					<p id="mail-note" class="mb-3 text-sm text-gray-600">{m.account_reset_note()}</p>
					{#if emailChanged}
						<p class="mb-1 text-sm">{m.account_email_needs_password()}</p>
						{@render passwordNow('profile')}
					{/if}
					{@render result('profile')}
					<button type="submit" disabled={busy !== null} class="btn">
						{busy === 'profile' ? m.account_saving() : m.account_save()}
					</button>
				</form>
			</details>
			<HelloPanel />
			<details>
				<summary>{m.account_username()}</summary>
				<form
					onsubmit={(e) => {
						e.preventDefault();
						void saveUsername();
					}}
				>
					<label for="username">{m.account_new_username()}</label>
					<input
						id="username"
						autocomplete="username"
						required
						bind:value={username}
						class="field mb-3 mt-1 w-full"
					/>
					{@render passwordNow('username')}
					{@render result('username')}
					<button type="submit" disabled={busy !== null} class="btn">
						{m.account_username_change()}
					</button>
				</form>
			</details>
			<details>
				<summary>{m.account_password()}</summary>
				<form
					onsubmit={(e) => {
						e.preventDefault();
						void savePassword();
					}}
				>
					{@render passwordNow('password')}
					<label for="new-password">{m.account_new_password()}</label>
					<input
						id="new-password"
						type="password"
						autocomplete="new-password"
						required
						bind:value={newPassword}
						class="field mb-3 mt-1 w-full"
					/>
					<p class="mb-3 text-sm text-gray-600">{m.account_password_note()}</p>
					{@render result('password')}
					<button type="submit" disabled={busy !== null} class="btn">
						{m.account_password_change()}
					</button>
				</form>
			</details>
			<p><a href={resolve('settings/safer')}>{m.safer_title()}</a></p>
			<p><a href={resolve('settings/card')}>{m.card_title()}</a></p>
			<SharedPhone />
			<p><a href={resolve('settings/phone')}>{m.phone_title()}</a></p>
			<details>
				<summary>{m.account_delete()}</summary>
				<form
					onsubmit={(e) => {
						e.preventDefault();
						void deleteAccount();
					}}
				>
					<p class="mb-4 text-gray-700">{m.account_delete_note()}</p>
					{#if deleting}
						{@render passwordNow('delete')}
						{@render result('delete')}
						<div class="flex gap-3">
							<button type="submit" disabled={busy !== null} class="btn btn-danger">
								{m.account_delete_confirm()}
							</button>
							<button type="button" onclick={() => (deleting = false)} class="btn">
								{m.members_cancel()}
							</button>
						</div>
					{:else}
						<button type="button" onclick={() => (deleting = true)} class="btn btn-warn">
							{m.account_delete_start()}
						</button>
					{/if}
				</form>
			</details>
		</div>
	</div>
{/if}
