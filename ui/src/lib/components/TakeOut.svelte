<script lang="ts">
	import ExportButton from '#lib/components/ExportButton.svelte';
	import * as m from '#lib/i18n/messages.js';

	const { groupId }: { groupId: number } = $props();
	const look = 'border border-gray-900 px-4 py-2 font-body hover:bg-gray-900 hover:text-white';
</script>

<details class="my-4 font-body">
	<summary class="cursor-pointer">{m.takeout_title()}</summary>
	<div class="mt-3 space-y-4">
		<div>
			<ExportButton kind="folders" id={groupId} label={m.takeout_folders()} class={look} />
			<p class="mt-1 text-sm text-gray-700">{m.takeout_folders_note()}</p>
		</div>
		<div>
			<ExportButton kind="group" id={groupId} label={m.takeout_papad()} class={look} />
			<p class="mt-1 text-sm text-gray-700">{m.takeout_papad_note()} {m.takeout_stick()}</p>
		</div>
	</div>
</details>
