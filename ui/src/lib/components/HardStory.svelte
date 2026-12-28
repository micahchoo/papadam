<script lang="ts">
	import type { Snippet } from 'svelte';
	import * as m from '#lib/i18n/messages.js';

	/** Without a warning the content shows at once */
	const { warning, children }: { warning: string; children: Snippet } = $props();
	let open = $state(false);
</script>

{#if warning && !open}
	<section class="rounded-card border border-line bg-white p-6 font-body">
		<h2 class="font-heading text-xl font-bold">{m.warning_title()}</h2>
		<p class="mt-2 text-lg">{warning}</p>
		<button class="btn mt-4" onclick={() => (open = true)}>
			{m.warning_go_on()}
		</button>
	</section>
{:else}
	{@render children()}
{/if}
