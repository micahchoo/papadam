<script lang="ts">
	import { onMount } from 'svelte';
	import { page } from '$app/state';
	import { isAxiosError, receipts } from '#lib/api.ts';
	import type { OnPaper } from '#lib/api.ts';
	import HardStory from '#lib/components/HardStory.svelte';
	import MediaPlayer from '#lib/components/MediaPlayer.svelte';
	import TakeBackAsk from '#lib/components/TakeBackAsk.svelte';
	import * as m from '#lib/i18n/messages.js';

	/** For the speaker, who may have no account: hear it, or ask to take it away */
	const key = $derived(page.params['key'] ?? '');
	let story = $state.raw<OnPaper | null>(null);
	let problem = $state('');

	async function load(): Promise<void> {
		problem = '';
		try {
			story = (await receipts.get(key)).data;
		} catch (err) {
			problem =
				isAxiosError(err) && err.response?.status === 404 ? m.receipt_unknown() : m.join_failed();
		}
	}
	onMount(load);
</script>

<svelte:head><title>{story?.name ?? m.receipt_yours()}</title></svelte:head>

<div class="mx-auto max-w-md px-4 py-8 font-body">
	{#if problem}
		<p role="alert">{problem}</p>
		<button class="btn mt-4" onclick={() => void load()}>{m.activity_again()}</button>
	{:else if !story}
		<p>{m.activity_loading()}</p>
	{:else}
		<p>{m.receipt_yours()}</p>
		<h1 class="mt-1 break-words">{story.name}</h1>
		<p class="mb-4 text-gray-600">{[story.speaker, story.place].filter(Boolean).join(' · ')}</p>
		<HardStory warning={story.warning}>
			{#if story.upload}
				<MediaPlayer
					src={story.upload}
					streamUrl={story.stream_url}
					sound={story.file_extension.startsWith('audio/')}
					soundShape={story.sound_shape}
					controls={true}
				/>
			{:else}<p>{m.recording_preparing()}</p>{/if}
		</HardStory>
		<TakeBackAsk uuid={story.uuid} kind="take_back" paper={key} />
	{/if}
</div>
