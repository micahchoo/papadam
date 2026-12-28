<script lang="ts">
	import { onMount } from 'svelte';
	import { page } from '$app/state';
	import { goto } from '$app/navigation';
	import { resolve } from '$app/paths';
	import { auth, invites, isAxiosError } from '#lib/api.ts';
	import type { Invitation } from '#lib/api.ts';
	import { currentUser } from '#lib/stores.ts';
	import { withNext } from '#lib/next.ts';
	import * as m from '#lib/i18n/messages.js';

	const token = $derived(page.params['token'] ?? '');
	let invitation = $state<Invitation | null>(null);
	let problem = $state<'' | 'ended' | 'offline'>('');
	let busy = $state(false);

	const what = (err: unknown) =>
		isAxiosError(err) && err.response?.status === 404 ? 'ended' : 'offline';

	async function load(): Promise<void> {
		problem = '';
		try {
			invitation = (await invites.get(token)).data;
		} catch (err) {
			problem = what(err);
		}
	}
	onMount(load);

	async function join(): Promise<void> {
		busy = true;
		problem = '';
		try {
			const { data } = await invites.join(token);
			// The rights of the person come from their list of collections
			currentUser.set((await auth.me()).data);
			await goto(resolve(`groups/${data.group}`));
		} catch (err) {
			problem = what(err);
		} finally {
			busy = false;
		}
	}
</script>

<div class="mx-auto max-w-md px-4 py-12 font-body">
	{#if problem === 'ended'}
		<h1 class="font-heading text-3xl font-black">{m.join_ended()}</h1>
		<p class="mt-3">{m.join_ended_note()}</p>
	{:else if invitation}
		<p>{m.join_invited()}</p>
		<h1 class="mt-1 break-words font-heading text-4xl font-black">{invitation.name}</h1>
		{#if invitation.is_member}
			<p class="mt-4">{m.join_member()}</p>
			<a
				href={resolve(`groups/${invitation.group}`)}
				class="mt-4 block bg-brand-primary px-6 py-4 text-center text-lg text-white"
			>
				{m.join_open()}
			</a>
		{:else}
			<p class="mt-4">
				{invitation.role === 'listener' ? m.invite_makes_listener() : m.invite_makes_contributor()}
			</p>
			{#if $currentUser}
				<button
					disabled={busy}
					onclick={() => void join()}
					class="mt-6 w-full bg-brand-primary px-6 py-4 text-lg text-white disabled:opacity-50"
				>
					{m.join_button()}
				</button>
			{:else}
				<a
					href={withNext(resolve('auth/register'), page.url.pathname)}
					class="mt-6 block bg-brand-primary px-6 py-4 text-center text-lg text-white"
				>
					{m.join_new()}
				</a>
				<a
					href={withNext(resolve('auth/login'), page.url.pathname)}
					class="mt-3 block border border-gray-900 px-6 py-4 text-center text-lg"
				>
					{m.join_known()}
				</a>
			{/if}
		{/if}
	{:else if !problem}
		<p class="text-gray-600">{m.activity_loading()}</p>
	{/if}
	{#if problem === 'offline'}
		<p role="alert" class="mt-4 text-red-700">
			{m.join_failed()}
			{#if !invitation}<button class="px-2 py-1 underline" onclick={() => void load()}>
					{m.activity_again()}
				</button>{/if}
		</p>
	{/if}
</div>
