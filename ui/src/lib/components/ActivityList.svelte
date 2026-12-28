<script lang="ts">
	import { resolve } from '$app/paths';
	import { groups } from '#lib/api.ts';
	import type { ActivityItem } from '#lib/api.ts';
	import * as m from '#lib/i18n/messages.js';
	import { dateLocale } from '#lib/stores.ts';

	const { groupId }: { groupId: number } = $props();

	let items = $state<ActivityItem[]>([]);
	let more = $state(false);
	let status = $state<'closed' | 'loading' | 'ready' | 'failed'>('closed');

	async function load(): Promise<void> {
		status = 'loading';
		try {
			const { data } = await groups.activity(groupId, items.at(-1)?.id);
			items = [...items, ...data.items];
			more = data.more;
			status = 'ready';
		} catch {
			status = 'failed';
		}
	}

	const DID = {
		added: m.did_added,
		changed: m.did_changed,
		removed: m.did_removed,
		restored: m.did_restored
	};
	const KIND = {
		recording: m.did_recording,
		note: m.did_note,
		person: m.did_person,
		collection: m.did_collection,
		thing: m.did_thing,
		to_do: m.did_to_do
	};
	const when = (at: string): string =>
		new Date(at).toLocaleString($dateLocale, {
			day: 'numeric',
			month: 'short',
			hour: '2-digit',
			minute: '2-digit'
		});
</script>

<details
	class="mt-4 font-body"
	ontoggle={(e: Event) => {
		if ((e.currentTarget as HTMLDetailsElement).open && status === 'closed') void load();
	}}
>
	<summary class="cursor-pointer py-2">{m.did_title()}</summary>
	{#if status === 'ready' && !items.length}<p>{m.did_none()}</p>{/if}
	<ul class="divide-y divide-gray-200">
		{#each items as a (a.id)}
			<li class="py-2">
				<span class="font-bold">{a.who || m.did_guest()}</span>
				{DID[a.did]()}
				<span class="block break-words">
					{KIND[a.kind]()}: {#if a.recording && a.did !== 'removed'}<a
							class="underline"
							href={resolve(`groups/${groupId}/media/${a.recording}`)}
						>
							{a.name}
						</a>
					{:else}
						{a.name}
					{/if}
				</span>
				<time class="block text-sm text-gray-600" datetime={a.at}>{when(a.at)}</time>
			</li>
		{/each}
	</ul>
	{#if status === 'loading'}<p class="text-gray-600">{m.activity_loading()}</p>
	{:else if status === 'failed'}<p role="alert" class="text-red-700">
			{m.activity_failed()}
			<button class="underline" onclick={() => void load()}>{m.activity_again()}</button>
		</p>
	{:else if more}<button class="btn mt-2" onclick={() => void load()}>
			{m.search_more()}
		</button>{/if}
</details>
