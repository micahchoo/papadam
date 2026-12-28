<script lang="ts">
	import type { Snippet } from 'svelte';
	import { page } from '$app/stores';

	const { children }: { children: Snippet } = $props();
</script>

<!-- From one recording straight to another, SvelteKit keeps the page: it would go on
     showing the first one. A new key makes a new page. -->
{#key $page.params['slug']}
	{@render children()}
{/key}
