<script lang="ts">
	import type { Snippet } from 'svelte';

	// A closed place for tools that a listener does not need. docs/architecture/places.md
	// says which drawers exist.
	// What is inside lives also while it is closed. Bind "open" to wait with costly work.
	let {
		title,
		open = $bindable(false),
		children
	}: { title: string; open?: boolean; children: Snippet } = $props();
</script>

<details bind:open class="border-t border-line font-body last:border-b">
	<summary class="cursor-pointer py-3 text-lg">{title}</summary>
	<div class="pb-4">{@render children()}</div>
</details>
