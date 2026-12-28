<script lang="ts">
	import type { Snippet } from 'svelte';
	import type { MediaStore } from '#lib/api.ts';
	import RecordingArt from '#lib/components/RecordingArt.svelte';
	import { dateLocale } from '#lib/stores.ts';
	import { whenText } from '#lib/when.ts';

	/** One recording, the same in every list: a link to it, or a button that chooses it */
	const {
		recording: r,
		href,
		onchoose,
		place = true,
		children
	}: {
		recording: MediaStore;
		href?: string;
		onchoose?: () => void;
		/** Say which collection it is in */
		place?: boolean;
		children?: Snippet;
	} = $props();
	// The whole row is the target, also for a thumb
	const look =
		'block break-words text-left text-lg font-semibold after:absolute after:inset-0 group-hover:underline';
	const facts = $derived([
		...(r.speaker ? [r.speaker] : []),
		...(r.language ? [r.language] : []),
		...(place ? [r.group.name] : []),
		r.happened
			? whenText(r.happened, $dateLocale)
			: new Date(r.created_at).toLocaleDateString($dateLocale, { dateStyle: 'medium' })
	]);
</script>

<li class="py-3 font-body">
	<div class="group relative flex items-center gap-4">
		<RecordingArt recording={r} class="h-16 w-16 shrink-0 overflow-hidden rounded-xl" />
		<div class="min-w-0 flex-1">
			{#if onchoose}<button class={look} onclick={onchoose}>{r.name}</button>{:else}<a
					{href}
					class={look}
				>
					{r.name}
				</a>{/if}
			<p class="text-gray-600">{facts.join(' · ')}</p>
		</div>
	</div>
	{@render children?.()}
</li>
