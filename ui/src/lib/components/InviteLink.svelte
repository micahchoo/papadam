<script lang="ts">
	import { onMount } from 'svelte';
	import { base } from '$app/paths';
	import { groups } from '$lib/api';
	import type { Invite, InviteRole } from '$lib/api';
	import { dateLocale } from '$lib/stores';
	import QrCode from './QrCode.svelte';
	import * as m from '$lib/i18n/messages';

	const { groupId, name }: { groupId: number; name: string } = $props();

	let invite = $state<Invite | null>(null);
	let loaded = $state(false);
	let busy = $state(false);
	let copied = $state(false);
	let error = $state('');

	const link = $derived(invite ? `${window.location.origin}${base}/join/${invite.token}` : '');
	const canShare = typeof navigator.share === 'function';

	async function run(action: () => Promise<{ data: { invite: Invite | null } }>): Promise<void> {
		busy = true;
		error = '';
		copied = false;
		try {
			invite = (await action()).data.invite;
			loaded = true;
		} catch {
			error = m.members_error();
		} finally {
			busy = false;
		}
	}

	onMount(() => void run(() => groups.invite(groupId)));

	const make = (role: InviteRole) => void run(() => groups.makeInvite(groupId, role));

	async function copy(): Promise<void> {
		try {
			await navigator.clipboard.writeText(link);
			copied = true;
		} catch {
			error = m.invite_copy_failed();
		}
	}

	async function share(): Promise<void> {
		try {
			await navigator.share({ title: name, text: m.invite_share_text({ name }), url: link });
		} catch {
			// The person closed the share window
		}
	}
</script>

<section class="mt-4 border-t border-gray-200 pt-4">
	{#if invite}
		<QrCode text={link} label={m.invite_qr({ name })} />
		<p class="mt-2">{invite.role === 'listener' ? m.invite_they_listen() : m.invite_they_add()}</p>
		<p class="text-sm text-gray-600">
			{m.invite_until({ date: new Date(invite.expires_at).toLocaleDateString($dateLocale, { dateStyle: 'medium' }) })}
		</p>
		<input readonly aria-label={m.invite_link()} value={link} onfocus={(e) => e.currentTarget.select()} class="mt-3 w-full border border-gray-300 bg-white px-3 py-2.5 text-sm" />
		<div class="mt-3 flex flex-wrap gap-3">
			{#if canShare}<button onclick={() => void share()} class="bg-brand-primary px-5 py-2.5 text-white">{m.invite_share()}</button>{/if}
			<button onclick={() => void copy()} class="border border-gray-900 px-5 py-2.5">{copied ? m.invite_copied() : m.invite_copy()}</button>
			<button disabled={busy} onclick={() => void run(() => groups.stopInvite(groupId))} class="px-3 py-2 text-red-700 underline">{m.invite_stop()}</button>
		</div>
	{:else if loaded}
		<p class="mb-3">{m.invite_question()}</p>
		<div class="flex flex-wrap gap-3">
			<button disabled={busy} onclick={() => make('contributor')} class="border border-gray-900 px-5 py-2.5 disabled:opacity-50">{m.invite_can_add()}</button>
			<button disabled={busy} onclick={() => make('listener')} class="border border-gray-900 px-5 py-2.5 disabled:opacity-50">{m.invite_can_listen()}</button>
		</div>
	{/if}
	{#if error}<p role="alert" class="mt-2 text-red-700">{error}</p>{/if}
</section>
