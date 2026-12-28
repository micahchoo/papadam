<script lang="ts">
	import { onDestroy } from 'svelte';
	import { archive, linkProblem } from '#lib/api.ts';
	import type { LinkProblem, MediaStore } from '#lib/api.ts';
	import { pollJob } from '#lib/events.ts';
	import type { JobPoller } from '#lib/events.ts';
	import * as m from '#lib/i18n/messages.js';

	const {
		groupId,
		name,
		onadded
	}: { groupId: number; name: string; onadded: (recording: MediaStore) => void } = $props();

	const WHY: Record<LinkProblem, () => string> = {
		no_recording: m.link_no_recording,
		unreachable: m.link_unreachable,
		not_public: m.link_not_public,
		no_address: m.link_no_address,
		too_large: m.link_too_large
	};

	let url = $state('');
	let busy = $state(false);
	let error = $state('');
	let poller: JobPoller | null = null;
	onDestroy(() => poller?.stop());

	async function fetchIt(): Promise<void> {
		if (!url.trim()) return;
		busy = true;
		error = '';
		try {
			const { data } = await archive.fromLink(url.trim(), groupId, name);
			poller = pollJob(data.job_id, (status) => {
				if (status === 'complete')
					void archive.get(data.uuid).then(
						({ data: made }) => onadded(made),
						() => fail(m.link_failed())
					);
				if (status === 'failed' || status === 'not_found') fail(m.link_failed());
			});
		} catch (err) {
			const problem = linkProblem(err);
			fail(problem ? WHY[problem]() : m.link_failed());
		}
	}

	function fail(why: string): void {
		busy = false;
		error = why;
	}
</script>

<details class="mb-4 w-full border border-gray-400 px-3 text-sm">
	<summary class="cursor-pointer py-3 text-center">{m.link_title()}</summary>
	<label class="block">
		{m.link_label()}<input
			type="url"
			bind:value={url}
			disabled={busy}
			placeholder="https://"
			class="mt-1 w-full border border-gray-400 px-3 py-2"
		/>
	</label>
	<p class="mt-1 text-gray-600">{m.link_note()}</p>
	<button
		type="button"
		class="my-3 bg-brand-primary px-5 py-2.5 text-white disabled:opacity-50"
		disabled={busy || !url.trim()}
		onclick={() => void fetchIt()}
	>
		{m.link_go()}
	</button>
	{#if busy}<p role="status" class="mb-3">{m.link_busy()}</p>{/if}
	{#if error}<p role="alert" class="mb-3 text-red-700">{error}</p>{/if}
</details>
