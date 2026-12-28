<script lang="ts">
	import { groups } from '$lib/api';
	import type { Speaker } from '$lib/api';
	import * as m from '$lib/i18n/messages';

	let { value = $bindable(), groupId }: { value: string; groupId: number } = $props();

	// The lint parser does not know this rune yet; svelte-check does
	// eslint-disable-next-line @typescript-eslint/no-unsafe-assignment, @typescript-eslint/no-unsafe-call
	const id = $props.id();
	let known = $state<Speaker[]>([]);

	/** One spelling for one person keeps their recordings together */
	async function suggest(): Promise<void> {
		if (known.length) return;
		known = await groups.speakers(groupId).then((r) => r.data, () => []);
	}
</script>

<label class="mb-2 block text-sm font-medium text-gray-600" for="{id}-speaker">{m.speaker_label()}</label>
<input
	id="{id}-speaker"
	type="text"
	bind:value
	maxlength="200"
	list="{id}-known"
	autocomplete="off"
	onfocus={() => void suggest()}
	class="mb-4 w-full rounded border border-gray-300 px-4 py-2 focus:outline-none focus:ring focus:ring-blue-200"
/>
<datalist id="{id}-known">{#each known as s (s.name)}<option value={s.name}></option>{/each}</datalist>
