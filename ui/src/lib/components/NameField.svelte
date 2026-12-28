<script lang="ts">
	import type { Speaker } from '#lib/api.ts';

	/** A name that others may have written before. One spelling keeps the same things together. */
	let {
		value = $bindable(),
		label,
		most,
		known
	}: {
		value: string;
		label: string;
		most: number;
		known: () => Promise<{ data: Speaker[] }>;
	} = $props();

	const id = $props.id();
	let names = $state<Speaker[]>([]);

	async function suggest(): Promise<void> {
		if (names.length) return;
		names = await known().then(
			(r) => r.data,
			() => []
		);
	}
</script>

<label class="mb-2 block text-sm font-medium text-gray-600" for="{id}-name">{label}</label>
<input
	id="{id}-name"
	type="text"
	bind:value
	maxlength={most}
	list="{id}-known"
	autocomplete="off"
	onfocus={() => void suggest()}
	class="field mb-4 w-full"
/>
<datalist id="{id}-known">
	{#each names as n (n.name)}<option value={n.name}></option>{/each}
</datalist>
