<script lang="ts">
	import { groups } from '#lib/api.ts';
	import { alike } from '#lib/alike.ts';
	import * as m from '#lib/i18n/messages.js';

	interface Tag {
		id: number;
		name: string;
		value: number;
	}
	const { groupId, tags, onjoined }: { groupId: number; tags: Tag[]; onjoined: () => void } =
		$props();

	let chosen = $state<number[]>([]);
	let name = $state('');
	let busy = $state(false);
	let failed = $state(false);

	const picked = $derived(tags.filter((t) => chosen.includes(t.id)));
	const doubles = $derived(alike(tags));

	/** The word that is used most is the best guess for the one to keep */
	function choose(ids: number[]): void {
		chosen = ids;
		name =
			[...tags].filter((t) => ids.includes(t.id)).sort((a, b) => b.value - a.value)[0]?.name ?? '';
	}

	async function join(e: SubmitEvent): Promise<void> {
		e.preventDefault();
		busy = true;
		failed = false;
		try {
			await groups.mergeTags(groupId, chosen, name);
			choose([]);
			onjoined();
		} catch {
			failed = true;
		} finally {
			busy = false;
		}
	}
</script>

<details class="mt-4">
	<summary class="cursor-pointer">{m.tags_join_title()}</summary>
	{#if doubles.length}
		<p class="mt-2">{m.tags_join_guess()}</p>
		<div class="mt-1 flex flex-wrap gap-2">
			{#each doubles as same (same[0]?.id)}
				<button
					class="border border-gray-900 px-3 py-2"
					onclick={() => choose(same.map((t) => t.id))}
				>
					{same.map((t) => t.name).join(' + ')}
				</button>
			{/each}
		</div>
	{/if}
	<p class="mt-3">{m.tags_join_how()}</p>
	<div class="mt-1 flex max-h-60 flex-wrap gap-x-4 overflow-y-auto">
		{#each tags as t (t.id)}
			<label class="flex min-h-10 items-center gap-2">
				<input
					type="checkbox"
					class="h-5 w-5"
					checked={chosen.includes(t.id)}
					onchange={() =>
						choose(chosen.includes(t.id) ? chosen.filter((c) => c !== t.id) : [...chosen, t.id])}
				/>
				{t.name}
			</label>
		{/each}
	</div>
	{#if picked.length > 1}
		<form class="mt-3" onsubmit={join}>
			<label class="block">
				{m.tags_join_name()}
				<input
					bind:value={name}
					required
					maxlength="100"
					class="mt-1 block w-full border border-gray-400 bg-white p-2"
				/>
			</label>
			<button
				class="mt-2 bg-brand-primary px-5 py-3 text-white disabled:opacity-50"
				disabled={busy || !name.trim()}
			>
				{m.tags_join_do({
					tags: picked.map((t) => t.name).join(', '),
					name: name.trim().toLowerCase()
				})}
			</button>
		</form>
	{/if}
	{#if failed}<p role="alert" class="mt-2 text-red-700">{m.join_failed()}</p>{/if}
</details>
