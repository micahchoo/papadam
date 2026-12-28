<script lang="ts">
	import type { Snippet } from 'svelte';
	import * as m from '#lib/i18n/messages.js';

	/** Without a warning the content shows at once */
	const { warning, children }: { warning: string; children: Snippet } = $props();
	let open = $state(false);
</script>

{#if warning && !open}
	<section class="border-2 border-gray-900 bg-white p-6 font-body">
		<h2 class="font-heading text-xl font-bold">{m.warning_title()}</h2>
		<p class="mt-2 text-lg">{warning}</p>
		<button
			class="mt-4 border border-gray-900 px-6 py-3 hover:bg-gray-900 hover:text-white"
			onclick={() => (open = true)}
		>
			{m.warning_go_on()}
		</button>
	</section>
{:else}
	{@render children()}
{/if}
