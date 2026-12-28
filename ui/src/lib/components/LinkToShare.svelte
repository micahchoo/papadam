<script lang="ts">
	import type { Snippet } from 'svelte';
	import QrCode from './QrCode.svelte';
	import * as m from '$lib/i18n/messages';

	interface Props {
		link: string;
		/** For who cannot see the code */
		label: string;
		/** Goes with the link into a chat */
		title: string;
		text: string;
		busy: boolean;
		onstop: () => void;
		/** What the link allows */
		children: Snippet;
	}
	const { link, label, title, text, busy, onstop, children }: Props = $props();

	let copied = $state(false);
	let failed = $state(false);
	const canShare = typeof navigator.share === 'function';

	async function copy(): Promise<void> {
		failed = false;
		try {
			await navigator.clipboard.writeText(link);
			copied = true;
		} catch {
			failed = true;
		}
	}

	async function share(): Promise<void> {
		try {
			await navigator.share({ title, text, url: link });
		} catch {
			// The person closed the share window
		}
	}
</script>

<QrCode text={link} {label} />
{@render children()}
<input readonly aria-label={m.invite_link()} value={link} onfocus={(e) => e.currentTarget.select()} class="mt-3 w-full border border-gray-300 bg-white px-3 py-2.5 text-sm" />
<div class="mt-3 flex flex-wrap gap-3">
	{#if canShare}<button onclick={() => void share()} class="bg-brand-primary px-5 py-2.5 text-white">{m.invite_share()}</button>{/if}
	<button onclick={() => void copy()} class="border border-gray-900 px-5 py-2.5">{copied ? m.invite_copied() : m.invite_copy()}</button>
	<button disabled={busy} onclick={onstop} class="px-3 py-2 text-red-700 underline">{m.invite_stop()}</button>
</div>
{#if failed}<p role="alert" class="mt-2 text-red-700">{m.invite_copy_failed()}</p>{/if}
