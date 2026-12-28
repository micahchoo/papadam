<script lang="ts">
	import type { Chapter } from '#lib/api.ts';
	import * as m from '#lib/i18n/messages.js';
	import { playbackPosition } from '#lib/stores.ts';

	/** Shows who speaks at this moment, and lets a listener hear one person only */
	let { turns, only = $bindable() }: { turns: Chapter[]; only: string } = $props();

	const people = $derived([...new Map(turns.map((t) => [t.name, t.picture])).entries()]);
	const speaking = $derived(turns.findLast((t) => t.start <= $playbackPosition)?.name);
</script>

<section class="my-4 font-body">
	<h2 class="text-lg">{m.turns_only()}</h2>
	<div class="mt-2 flex flex-wrap gap-2">
		<button
			class={['chip min-h-11', !only && 'bg-gray-900 text-white']}
			aria-pressed={!only}
			onclick={() => (only = '')}
		>
			{m.turns_all()}
		</button>
		{#each people as [name, picture] (name)}
			<button
				class={[
					'chip min-h-11',
					only === name && 'bg-gray-900 text-white',
					speaking === name && 'font-bold underline'
				]}
				aria-pressed={only === name}
				aria-current={speaking === name ? 'true' : undefined}
				onclick={() => (only = name)}
			>
				<span aria-hidden="true">{picture}</span>
				{name}
			</button>
		{/each}
	</div>
</section>
