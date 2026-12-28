<script lang="ts">
	import { onDestroy } from 'svelte';
	import { archive, shareAddress } from '#lib/api.ts';
	import type { MediaStore } from '#lib/api.ts';
	import { clock } from '#lib/clock.ts';
	import * as m from '#lib/i18n/messages.js';
	import { playbackPosition } from '#lib/stores.ts';

	const { recording }: { recording: MediaStore } = $props();
	const LENGTHS = [15, 30, 60];

	const video = $derived(recording.file_extension.startsWith('video/'));
	let file = $state.raw<File | null>(null);
	let address = $state('');
	let start = $state(0);
	let busy = $state(false);
	let failed = $state(false);

	/** Others cannot open a link to something closed */
	const link = $derived(
		recording.is_public && recording.group.is_public
			? `${shareAddress('media', recording.uuid)}?t=${Math.floor(start)}`
			: ''
	);
	const canSend = $derived(
		file !== null && 'canShare' in navigator && navigator.canShare({ files: [file] })
	);

	function forget(): void {
		if (address) URL.revokeObjectURL(address);
		address = '';
		file = null;
	}
	onDestroy(forget);

	async function make(seconds: number): Promise<void> {
		forget();
		busy = true;
		failed = false;
		start = $playbackPosition;
		try {
			const { data } = await archive.clip(recording.uuid, start, seconds);
			const ending = video ? 'mp4' : 'm4a';
			file = new File(
				[data],
				`${recording.name.replace(/[\\/:*?"<>|\s]+/g, ' ').slice(0, 60)}.${ending}`,
				{ type: video ? 'video/mp4' : 'audio/mp4' }
			);
			address = URL.createObjectURL(file);
		} catch {
			failed = true;
		} finally {
			busy = false;
		}
	}

	async function send(): Promise<void> {
		if (!file) return;
		try {
			await navigator.share({
				files: [file],
				text: link ? `${recording.name}\n${m.clip_whole()} ${link}` : recording.name
			});
		} catch (err) {
			// The person closed the window of the phone: that is no failure
			if (!(err instanceof DOMException && err.name === 'AbortError')) failed = true;
		}
	}
</script>

<details class="my-3 font-body">
	<summary class="cursor-pointer py-1">{m.clip_title()}</summary>
	{#if recording.licence === 'ask'}<p class="mt-2 border-l-4 border-gray-900 pl-3">
			{m.clip_ask()}
		</p>{/if}
	<p class="mt-2 text-sm text-gray-700">{m.clip_how()}</p>
	<div class="mt-2 flex flex-wrap gap-2">
		{#each LENGTHS as seconds (seconds)}
			<button
				class="border border-gray-900 px-3 py-2 text-sm hover:bg-gray-900 hover:text-white disabled:opacity-50"
				disabled={busy}
				onclick={() => void make(seconds)}
			>
				{m.clip_seconds({ seconds: String(seconds), time: clock($playbackPosition) })}
			</button>
		{/each}
	</div>
	{#if busy}<p role="status" class="mt-2">{m.activity_loading()}</p>{/if}
	{#if failed}<p role="alert" class="mt-2 text-red-700">{m.clip_failed()}</p>{/if}
	{#if file}
		<div class="mt-3">
			{#if video}
				<!-- svelte-ignore a11y_media_has_caption -->
				<video controls src={address} class="max-h-80 w-full bg-black"></video>
			{:else}
				<audio controls src={address} class="w-full"></audio>
			{/if}
			<div class="mt-2 flex flex-wrap items-center gap-3">
				{#if canSend}<button
						class="bg-brand-primary px-5 py-3 text-white"
						onclick={() => void send()}
					>
						{m.clip_share()}
					</button>{/if}
				<a href={address} download={file.name} class="border border-gray-900 px-4 py-2">
					{m.clip_save()}
				</a>
			</div>
			{#if link}<p class="mt-2 break-all text-sm">
					{m.clip_whole()} <a class="underline" href={link}>{link}</a>
				</p>{/if}
		</div>
	{/if}
</details>
