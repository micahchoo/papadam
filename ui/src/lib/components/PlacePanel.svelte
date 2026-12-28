<script lang="ts">
	import { archive } from '#lib/api.ts';
	import type { MediaStore, Place } from '#lib/api.ts';
	import MapPicture from '#lib/components/MapPicture.svelte';
	import * as m from '#lib/i18n/messages.js';

	const {
		recording,
		onchange
	}: { recording: MediaStore; onchange: (changed: MediaStore) => void } = $props();

	// The person changes a copy; nothing is stored before they say so
	// svelte-ignore state_referenced_locally
	let place = $state<Place>({
		place: recording.place ?? '',
		map_x: recording.map_x ?? null,
		map_y: recording.map_y ?? null
	});
	let open = $state(false);
	let busy = $state(false);
	let failed = $state(false);

	async function save(e: SubmitEvent): Promise<void> {
		e.preventDefault();
		busy = true;
		failed = false;
		try {
			onchange(
				(await archive.setPlace(recording.uuid, { ...place, place: place.place.trim() })).data
			);
			open = false;
		} catch {
			failed = true;
		} finally {
			busy = false;
		}
	}
</script>

<details class="my-3 font-body" bind:open>
	<summary class="cursor-pointer py-1">{m.place_title()}</summary>
	{#if open}
		<form class="mt-2 border-l-2 border-gray-300 pl-4" onsubmit={(e: SubmitEvent) => void save(e)}>
			<label>
				{m.place_name()}<input
					bind:value={place.place}
					maxlength="120"
					class="mb-3 mt-1 w-full border border-gray-400 bg-white px-3 py-2"
				/>
			</label>
			{#if recording.group.map_picture}
				<p class="mb-2">
					{m.place_touch()} <span class="text-sm text-gray-700">{m.place_careful()}</span>
				</p>
				<MapPicture
					src={recording.group.map_picture}
					onpoint={(x: number, y: number) => (place = { ...place, map_x: x, map_y: y })}
				>
					{#if place.map_x !== null}<span
							class="pointer-events-none absolute h-8 w-8 -translate-x-1/2 -translate-y-1/2 rounded-full border-4 border-white bg-red-700 shadow"
							style="left:{place.map_x}%;top:{place.map_y}%"
						></span>{/if}
				</MapPicture>
				{#if place.map_x !== null}<button
						type="button"
						class="py-2 text-red-700 underline"
						onclick={() => (place = { ...place, map_x: null, map_y: null })}
					>
						{m.place_no_spot()}
					</button>{/if}
			{/if}
			<div class="mt-3">
				<button disabled={busy} class="bg-brand-primary px-5 py-3 text-white disabled:opacity-50">
					{m.edit_save()}
				</button>
			</div>
			{#if failed}<p role="alert" class="mt-2 text-red-700">{m.exhibits_not_changed()}</p>{/if}
		</form>
	{/if}
</details>
