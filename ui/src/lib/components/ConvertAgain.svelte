<script lang="ts">
	import { onDestroy } from 'svelte';
	import { archive } from '#lib/api.ts';
	import type { MediaStore } from '#lib/api.ts';
	import { pollJob } from '#lib/events.ts';
	import type { JobPoller } from '#lib/events.ts';
	import * as m from '#lib/i18n/messages.js';

	const { uuid, ondone }: { uuid: string; ondone: (recording: MediaStore) => void } = $props();

	let status = $state<'idle' | 'busy' | 'failed'>('idle');
	let poller: JobPoller | null = null;

	async function again(): Promise<void> {
		status = 'busy';
		try {
			const { data } = await archive.convert(uuid);
			if (data.job_id) poller = pollJob(data.job_id, (job) => void seen(job));
			else status = 'failed';
		} catch {
			status = 'failed';
		}
	}

	async function seen(job: string): Promise<void> {
		if (job === 'failed' || job === 'not_found') status = 'failed';
		if (job !== 'complete') return;
		try {
			ondone((await archive.get(uuid)).data);
		} catch {
			status = 'failed';
		}
	}

	onDestroy(() => poller?.stop());
</script>

<p role="status" class="mb-4 border border-gray-300 bg-white px-4 py-3 font-body text-sm">
	{#if status === 'busy'}
		{m.upload_converting()}
	{:else}
		{status === 'failed' ? m.convert_failed_again() : m.convert_failed()}
		<button class="ml-1 px-2 py-1 font-bold underline" onclick={() => void again()}>
			{m.convert_again()}
		</button>
	{/if}
</p>
