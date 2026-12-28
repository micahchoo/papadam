<script lang="ts">
	import { onMount } from 'svelte';
	import { resolve } from '$app/paths';
	import { guests } from '#lib/api.ts';
	import type { GuestLink } from '#lib/api.ts';
	import { dateLocale } from '#lib/stores.ts';
	import CopyText from './CopyText.svelte';
	import LinkToShare from './LinkToShare.svelte';
	import * as m from '#lib/i18n/messages.js';

	const { groupId, name }: { groupId: number; name: string } = $props();

	let link = $state<GuestLink | null>(null);
	let loaded = $state(false);
	let busy = $state(false);
	let failed = $state(false);

	async function run(action: () => Promise<{ data: { link: GuestLink | null } }>): Promise<void> {
		busy = true;
		failed = false;
		try {
			link = (await action()).data.link;
			loaded = true;
		} catch {
			failed = true;
		} finally {
			busy = false;
		}
	}
	const chats = $derived(
		[
			{ service: 'WhatsApp', address: link?.chats.whatsapp },
			{ service: 'Telegram', address: link?.chats.telegram }
		].flatMap(({ service, address }) => (address === undefined ? [] : [{ service, address }]))
	);
	onMount(() => void run(() => guests.link(groupId)));
</script>

<section class="mt-4 border-t border-line pt-4">
	{#if link}
		<LinkToShare
			link="{window.location.origin}{resolve('')}guest/{link.token}"
			label={m.guest_qr({ name })}
			title={name}
			text={m.guest_share_text({ name })}
			{busy}
			onstop={() => void run(() => guests.stopLink(groupId))}
		>
			<p class="mt-2">{m.guest_left({ count: String(link.left) })}</p>
			<p>{m.guest_members_only()}</p>
			<p class="text-sm text-gray-600">
				{m.invite_until({
					date: new Date(link.expires_at).toLocaleDateString($dateLocale, { dateStyle: 'medium' })
				})}
			</p>
			{#if chats.length > 0}
				<p class="mt-4">{m.guest_chats()}</p>
				{#each chats as { service, address } (service)}
					<div class="mt-2"><CopyText text={address} label={m.guest_chat_link({ service })} /></div>
				{/each}
			{/if}
		</LinkToShare>
	{:else if loaded}
		<p class="mb-3">{m.guest_question()}</p>
		<div class="flex flex-wrap gap-3">
			<button
				disabled={busy}
				onclick={() => void run(() => guests.makeLink(groupId, 1))}
				class="btn"
			>
				{m.guest_one()}
			</button>
			<button
				disabled={busy}
				onclick={() => void run(() => guests.makeLink(groupId, 30))}
				class="btn"
			>
				{m.guest_many()}
			</button>
		</div>
	{/if}
	{#if failed}<p role="alert" class="mt-2 text-red-700">{m.members_error()}</p>{/if}
</section>
