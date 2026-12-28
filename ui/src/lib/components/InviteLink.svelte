<script lang="ts">
	import { onMount } from 'svelte';
	import { resolve } from '$app/paths';
	import { groups } from '#lib/api.ts';
	import type { Invite, InviteRole } from '#lib/api.ts';
	import { dateLocale } from '#lib/stores.ts';
	import LinkToShare from './LinkToShare.svelte';
	import * as m from '#lib/i18n/messages.js';

	const { groupId, name }: { groupId: number; name: string } = $props();

	let invite = $state<Invite | null>(null);
	let loaded = $state(false);
	let busy = $state(false);
	let error = $state('');

	async function run(action: () => Promise<{ data: { invite: Invite | null } }>): Promise<void> {
		busy = true;
		error = '';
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
</script>

<section class="mt-4 border-t border-gray-200 pt-4">
	{#if invite}
		<LinkToShare
			link="{window.location.origin}{resolve('')}join/{invite.token}"
			label={m.invite_qr({ name })}
			title={name}
			text={m.invite_share_text({ name })}
			{busy}
			onstop={() => void run(() => groups.stopInvite(groupId))}
		>
			<p class="mt-2">
				{invite.role === 'listener' ? m.invite_they_listen() : m.invite_they_add()}
			</p>
			<p class="text-sm text-gray-600">
				{m.invite_until({
					date: new Date(invite.expires_at).toLocaleDateString($dateLocale, { dateStyle: 'medium' })
				})}
			</p>
		</LinkToShare>
	{:else if loaded}
		<p class="mb-3">{m.invite_question()}</p>
		<div class="flex flex-wrap gap-3">
			<button
				disabled={busy}
				onclick={() => make('contributor')}
				class="border border-gray-900 px-5 py-2.5 disabled:opacity-50"
			>
				{m.invite_can_add()}
			</button>
			<button
				disabled={busy}
				onclick={() => make('listener')}
				class="border border-gray-900 px-5 py-2.5 disabled:opacity-50"
			>
				{m.invite_can_listen()}
			</button>
		</div>
	{/if}
	{#if error}<p role="alert" class="mt-2 text-red-700">{error}</p>{/if}
</section>
