<script lang="ts">
	import type { Snippet } from 'svelte';
	import CopyText from './CopyText.svelte';
	import QrCode from './QrCode.svelte';
	import * as m from '#lib/i18n/messages.js';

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

	const canShare = typeof navigator.share === 'function';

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
<div class="mt-3"><CopyText text={link} label={m.invite_link()} /></div>
<div class="mt-3 flex flex-wrap gap-3">
	{#if canShare}<button
			onclick={() => void share()}
			class="bg-brand-primary px-5 py-2.5 text-white"
		>
			{m.invite_share()}
		</button>{/if}
	<button disabled={busy} onclick={onstop} class="px-3 py-2 text-red-700 underline">
		{m.invite_stop()}
	</button>
</div>
