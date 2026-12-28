<script lang="ts">
	import type { Snippet } from 'svelte';

	// A closed place for tools that a listener does not need. docs/architecture/places.md
	// says which drawers exist.
	const { title, children }: { title: string; children: Snippet } = $props();
</script>

<details class="border-t border-line font-body last:border-b">
	<summary class="cursor-pointer py-3 text-lg">{title}</summary>
	<div class="pb-4">{@render children()}</div>
</details>
