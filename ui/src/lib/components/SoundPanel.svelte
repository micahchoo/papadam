<script lang="ts">
	import { onDestroy } from 'svelte';
	import { base } from '$app/paths';
	import { archive } from '$lib/api';
	import type { MediaStore } from '$lib/api';
	import { pollJob } from '$lib/events';
	import type { JobPoller } from '$lib/events';
	import * as m from '$lib/i18n/messages';

	const { recording, onchange }: { recording: MediaStore; onchange: (recording: MediaStore) => void } = $props();
	const sound = $derived(recording.file_extension.startsWith('audio/'));

	type Work = 'idle' | 'busy' | 'failed';
	let cleaning = $state<Work>('idle');
	let hiding = $state<Work>('idle');
	// The old name can tell who speaks, so it is not the suggestion
	// svelte-ignore state_referenced_locally
	let name = $state(m.hide_name_default({ group: recording.group.name }));
	let close = $state(true);
	let hidden = $state('');

	const pollers: JobPoller[] = [];
	onDestroy(() => pollers.forEach((p) => p.stop()));

	/** Wait until the server has done it; false when it could not */
	const finished = (job: string): Promise<boolean> =>
		new Promise((resolve) => {
			pollers.push(
				pollJob(job, (status) => {
					if (status === 'complete') resolve(true);
					if (status === 'failed' || status === 'not_found') resolve(false);
				})
			);
		});

	const refresh = async (): Promise<void> => onchange((await archive.get(recording.uuid)).data);

	async function clean(): Promise<void> {
		cleaning = 'busy';
		try {
			const good = await finished((await archive.cleanSound(recording.uuid)).data.job_id);
			if (good) await refresh();
			cleaning = good ? 'idle' : 'failed';
		} catch {
			cleaning = 'failed';
		}
	}

	async function takeAway(): Promise<void> {
		try {
			await archive.removeCleanSound(recording.uuid);
			await refresh();
		} catch {
			cleaning = 'failed';
		}
	}

	async function hide(e: SubmitEvent): Promise<void> {
		e.preventDefault();
		hiding = 'busy';
		hidden = '';
		try {
			const { data } = await archive.hideVoice(recording.uuid, name, close);
			if (close) await refresh();
			const good = await finished(data.job_id);
			hiding = good ? 'idle' : 'failed';
			if (good) hidden = data.uuid;
		} catch {
			hiding = 'failed';
		}
	}
</script>

{#snippet state(work: Work)}
	{#if work === 'busy'}<p role="status" class="mt-2">{m.sound_working()}</p>{/if}
	{#if work === 'failed'}<p role="alert" class="mt-2 text-red-700">{m.sound_failed()}</p>{/if}
{/snippet}

<details class="my-3 font-body">
	<summary class="cursor-pointer py-1">{m.sound_title()}</summary>
	<div class="mt-2 space-y-5 border-l-2 border-gray-300 pl-4">
		{#if sound}
			<div>
				{#if recording.clean_sound}
					<p>✓ {m.clean_ready()} <button class="px-1 py-2 underline" onclick={() => void takeAway()}>{m.clean_remove()}</button></p>
				{:else}
					<button class="border border-gray-900 px-4 py-2 hover:bg-gray-900 hover:text-white disabled:opacity-50" disabled={cleaning === 'busy'} onclick={() => void clean()}>{m.clean_make()}</button>
					<p class="mt-1 text-sm text-gray-700">{m.clean_note()}</p>
				{/if}
				{@render state(cleaning)}
			</div>
		{/if}
		<form onsubmit={(e: SubmitEvent) => void hide(e)}>
			<h3 class="font-bold">{m.hide_title()}</h3>
			<p class="mt-1 text-sm text-gray-700">{m.hide_note()}</p>
			<label class="mt-2 block">
				{m.hide_name()}
				<input bind:value={name} required maxlength="300" class="mt-1 w-full border border-gray-400 px-3 py-2" />
			</label>
			<label class="mt-2 flex items-center gap-2 py-1"><input type="checkbox" bind:checked={close} class="h-5 w-5" /> {m.hide_close()}</label>
			<button class="mt-2 border border-gray-900 px-4 py-2 hover:bg-gray-900 hover:text-white disabled:opacity-50" disabled={hiding === 'busy' || !name.trim()}>{m.hide_do()}</button>
			{@render state(hiding)}
			{#if hidden}<p role="status" class="mt-2">✓ <a class="font-bold underline" href="{base}/groups/{recording.group.id}/media/{hidden}">{m.hide_ready()}</a></p>{/if}
		</form>
	</div>
</details>
