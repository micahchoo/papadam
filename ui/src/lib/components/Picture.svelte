<script lang="ts">
	import { lowData } from '#lib/this-phone.ts';
	import * as m from '#lib/i18n/messages.js';

	/** A picture beside other things. A phone that uses little data fetches it at a touch. */
	const {
		src,
		alt,
		class: look = '',
		onerror
	}: { src: string; alt: string; class?: string; onerror?: () => void } = $props();

	let asked = $state('');

	function show(event: Event): void {
		// It often lies inside a link to the recording
		event.preventDefault();
		event.stopPropagation();
		asked = src;
	}
</script>

{#if $lowData && asked !== src}
	<button
		type="button"
		class="mb-2 border border-gray-400 bg-white px-3 py-2 font-body text-sm text-gray-900"
		onclick={show}
	>
		<span aria-hidden="true">🖼 </span>{m.picture_show()}
	</button>
{:else}
	<img {src} {alt} loading="lazy" class={look} {onerror} />
{/if}
