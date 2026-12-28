<script lang="ts">
	import Picture from '#lib/components/Picture.svelte';

	/** The photo of a recording in a list. The name stands beside it, so it needs no words. */
	const { src, class: look = '' }: { src: string | null; class?: string } = $props();

	/** Without a network, or with an old link, nothing is better than a broken picture */
	let broken = $state('');
</script>

{#if src && src !== broken}
	<Picture {src} alt="" class="object-cover {look}" onerror={() => (broken = src)} />
{/if}
