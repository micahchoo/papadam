<script lang="ts">
	import { resolve } from '$app/paths';
	import { groups } from '#lib/api.ts';
	import type { Speaker } from '#lib/api.ts';
	import * as m from '#lib/i18n/messages.js';

	const { groupId }: { groupId: number } = $props();

	let speakers = $state<Speaker[] | null>(null);
	let failed = $state(false);

	async function load(): Promise<void> {
		failed = false;
		try {
			speakers = (await groups.speakers(groupId)).data;
		} catch {
			failed = true;
		}
	}

	const songsOf = (speaker: string): string =>
		resolve(`search?${new URLSearchParams({ speaker, in: String(groupId) }).toString()}`);
</script>

<details
	class="mt-4 font-body"
	ontoggle={(e: Event) => {
		if ((e.currentTarget as HTMLDetailsElement).open && !speakers) void load();
	}}
>
	<summary class="cursor-pointer">{m.speakers_title()}</summary>
	{#if failed}
		<p role="alert" class="mt-3 text-red-700">
			{m.speakers_failed()}
			<button class="underline" onclick={() => void load()}>{m.activity_again()}</button>
		</p>
	{:else if !speakers}
		<p class="mt-3 text-gray-600">{m.activity_loading()}</p>
	{:else if speakers.length === 0}
		<p class="mt-3 text-gray-600">{m.speakers_none()}</p>
	{:else}
		<ul class="mt-3 flex flex-wrap gap-2">
			{#each speakers as s (s.name)}
				<li>
					<a
						href={songsOf(s.name)}
						class="block border border-gray-400 px-4 py-2 hover:bg-gray-100"
					>
						{s.name} <span class="text-sm text-gray-600">{s.count}</span>
					</a>
				</li>
			{/each}
		</ul>
	{/if}
</details>
