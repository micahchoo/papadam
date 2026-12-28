<script lang="ts">
	import * as m from '#lib/i18n/messages.js';
	import type { Part } from '#lib/parts.ts';

	/** Links, so a part has an address. They take no step in the history. */
	const { parts, chosen, address }: { parts: Part[]; chosen: string; address: string } = $props();
</script>

{#if parts.length > 1}
	<nav
		aria-label={m.part_list()}
		class="my-6 flex rounded-full bg-gray-200 p-1 font-body"
		data-sveltekit-replacestate
		data-sveltekit-noscroll
	>
		{#each parts as p, i (p.id)}
			<a
				href={i ? `${address}?part=${p.id}` : address}
				aria-current={chosen === p.id ? 'page' : undefined}
				class={[
					'flex min-h-11 flex-auto items-center justify-center rounded-full px-2 text-center',
					chosen === p.id ? 'bg-surface font-semibold shadow-sm' : 'text-gray-700 hover:underline'
				]}
			>
				{p.name}
			</a>
		{/each}
	</nav>
{/if}
