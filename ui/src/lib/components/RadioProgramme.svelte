<script lang="ts">
	import { onDestroy } from 'svelte';
	import { playLists } from '#lib/api.ts';
	import type { PlayList } from '#lib/api.ts';
	import VoiceField from '#lib/components/VoiceField.svelte';
	import { jobDone } from '#lib/events.ts';
	import * as m from '#lib/i18n/messages.js';

	const { list, onchange }: { list: PlayList; onchange: (list: PlayList) => void } = $props();

	let work = $state<'idle' | 'busy' | 'failed'>('idle');
	const gone = new AbortController();
	onDestroy(() => gone.abort());

	const toAsk = $derived(
		list.recordings.filter((r) => r.licence === 'ask').map((r) => `“${r.name}”`)
	);

	async function make(): Promise<void> {
		work = 'busy';
		try {
			const good = await jobDone(
				(await playLists.makeProgramme(list.uuid)).data.job_id,
				gone.signal
			);
			if (good) onchange((await playLists.get(list.uuid)).data);
			work = good ? 'idle' : 'failed';
		} catch {
			work = 'failed';
		}
	}
	const greeting = (answer: { data: PlayList }): string => {
		onchange(answer.data);
		return answer.data.greeting;
	};
</script>

<details class="font-body">
	<summary>{m.radio_title()}</summary>
	<p class="mb-4">{m.radio_note()}</p>
	{#if toAsk.length}<p class="mb-4 border-l-4 border-gray-900 pl-3">
			{m.radio_ask({ names: toAsk.join(', ') })}
		</p>{/if}
	<p class="mb-2">{m.radio_greeting()}</p>
	<VoiceField
		label={m.radio_greeting()}
		url={list.greeting}
		removeLabel={m.radio_greeting_remove()}
		save={async (voice: File) => greeting(await playLists.greet(list.uuid, voice))}
		remove={async () => greeting(await playLists.removeGreeting(list.uuid))}
		onchange={() => undefined}
	/>
	<div class="mt-4 flex flex-wrap gap-3">
		{#if list.programme}
			<a class="btn btn-main" href={list.programme} download="{list.name}.mp3">{m.radio_get()}</a>
		{/if}
		<button
			class={['btn', !list.programme && 'btn-main']}
			disabled={work === 'busy'}
			onclick={() => void make()}
		>
			{m.radio_make()}
		</button>
	</div>
	{#if list.programme}<p class="mt-2 text-gray-600">{m.radio_again()}</p>{/if}
	{#if work === 'busy'}<p role="status" class="mt-3">{m.sound_working()}</p>{/if}
	{#if work === 'failed'}<p role="alert" class="mt-3 text-red-700">{m.sound_failed()}</p>{/if}
</details>
