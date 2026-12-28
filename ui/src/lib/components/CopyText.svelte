<script lang="ts">
	import * as m from '#lib/i18n/messages.js';

	/** A line of text to take to another place */
	const { text, label }: { text: string; label: string } = $props();
	let copied = $state(false);
	let failed = $state(false);

	async function copy(): Promise<void> {
		failed = false;
		try {
			await navigator.clipboard.writeText(text);
			copied = true;
		} catch {
			failed = true;
		}
	}
</script>

<div class="flex flex-wrap gap-2">
	<input
		readonly
		aria-label={label}
		value={text}
		onfocus={(e: FocusEvent) => (e.currentTarget as HTMLInputElement).select()}
		class="min-w-0 flex-1 basis-56 border border-gray-300 bg-white px-3 py-2.5 text-sm"
	/>
	<button type="button" onclick={() => void copy()} class="border border-gray-900 px-5 py-2.5">
		{copied ? m.invite_copied() : m.invite_copy()}
	</button>
</div>
{#if failed}<p role="alert" class="mt-2 text-red-700">{m.invite_copy_failed()}</p>{/if}
