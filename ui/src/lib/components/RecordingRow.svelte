<script lang="ts">
	import type { Snippet } from 'svelte';
	import type { MediaStore } from '#lib/api.ts';
	import Cover from '#lib/components/Cover.svelte';
	import { dateLocale } from '#lib/stores.ts';
	import { whenText } from '#lib/when.ts';

	/** One recording in a list: a link to it, or a button that chooses it */
	const {
		recording: r,
		href,
		onchoose,
		children
	}: { recording: MediaStore; href?: string; onchoose?: () => void; children?: Snippet } = $props();
	const look = 'text-left font-heading text-lg font-bold hover:underline';
</script>

<li class="flow-root py-4 font-body">
	<Cover src={r.cover} class="float-right ml-3 h-16 w-24" />
	{#if onchoose}<button class={look} onclick={onchoose}>{r.name}</button>{:else}<a
			{href}
			class={look}
		>
			{r.name}
		</a>{/if}
	<p class="text-sm text-gray-600">
		{r.speaker ? `${r.speaker} · ` : ''}{r.group.name} &middot; {r.happened
			? whenText(r.happened, $dateLocale)
			: new Date(r.created_at).toLocaleDateString($dateLocale, { dateStyle: 'medium' })}
	</p>
	{#if r.tags.length > 0}<p class="mt-1 text-sm text-gray-600">
			{r.tags.map((t) => t.name).join(', ')}
		</p>{/if}
	{@render children?.()}
</li>
