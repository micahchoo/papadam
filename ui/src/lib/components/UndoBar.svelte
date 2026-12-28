<script lang="ts">
	import { undoOffer } from '#lib/undo.ts';
	import * as m from '#lib/i18n/messages.js';

	const SECONDS = 10;
	let status = $state<'idle' | 'busy' | 'failed'>('idle');
	/** The clock stands still while the pointer or the keyboard is on the bar */
	let waiting = $state(false);

	$effect(() => {
		if (!$undoOffer || waiting || status === 'busy') return;
		const timer = setTimeout(() => undoOffer.set(null), SECONDS * 1000);
		return () => clearTimeout(timer);
	});
	$effect(() => {
		if ($undoOffer) status = 'idle';
	});

	async function undo(): Promise<void> {
		const offer = $undoOffer;
		if (!offer) return;
		status = 'busy';
		try {
			await offer.undo();
			status = 'idle';
			// Not when something else was deleted in the meantime
			undoOffer.update((now) => (now === offer ? null : now));
		} catch {
			status = 'failed';
		}
	}
</script>

{#if $undoOffer}
	<div
		role="status"
		class="fixed inset-x-4 bottom-20 z-50 mx-auto flex max-w-md items-center justify-between gap-4 rounded-card bg-gray-900 px-4 py-3 font-body text-white shadow-lg"
		onpointerenter={() => (waiting = true)}
		onpointerleave={() => (waiting = false)}
		onfocusin={() => (waiting = true)}
		onfocusout={() => (waiting = false)}
	>
		<span>{status === 'failed' ? m.undo_failed() : $undoOffer.text}</span>
		<button
			class="px-3 py-2 text-lg font-bold underline disabled:opacity-50"
			disabled={status === 'busy'}
			onclick={() => void undo()}
		>
			{m.undo_button()}
		</button>
	</div>
{/if}
