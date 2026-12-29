<script lang="ts">
	import { onMount } from 'svelte';
	import { resolve } from '$app/paths';
	import { page } from '$app/state';
	import type { MediaStore } from '#lib/api.ts';
	import EventScreen from '#lib/components/EventScreen.svelte';
	import * as m from '#lib/i18n/messages.js';
	import { allRecordings } from '#lib/keep.ts';

	const groupId = $derived(Number(page.params['id'] ?? 0));

	let recordings = $state<MediaStore[]>([]);
	let status = $state<'loading' | 'ready' | 'failed'>('loading');
	let on = $state(false);

	/** A hall is public, and nobody there can choose not to hear a hard story */
	const fits = (r: MediaStore): boolean =>
		r.is_public && r.group.is_public && !r.warning && !!(r.upload || r.stream_url);
	const shown = $derived(recordings.filter(fits));

	/** The links to the files work for two hours at least */
	const OLD_MS = 60 * 60 * 1000;
	let readAt = 0;
	let reading = false;
	/** When the server gave the answers of the last reading */
	let given: unknown[] = [];

	async function read(): Promise<MediaStore[]> {
		const dates: unknown[] = [];
		const began = Date.now();
		const found = await allRecordings(groupId, async ({ headers }) => {
			const date: unknown = headers['date'];
			// Without a network the service worker gives the answer from before, with its old links
			if (date && given.includes(date)) throw new Error('[dev] this answer is not new');
			dates.push(date);
		});
		// The screen stays as it is when nothing is left to show
		if (on && !found.some(fits)) throw new Error('[dev] nothing to show');
		given = dates;
		readAt = began;
		return found;
	}

	/** The next one does not wait for this. When it fails, the next turn tries again. */
	async function readAgain(): Promise<void> {
		if (reading || Date.now() - readAt <= OLD_MS) return;
		reading = true;
		try {
			recordings = await read();
		} catch {
			// The old list goes on
		} finally {
			reading = false;
		}
	}

	onMount(async () => {
		try {
			recordings = await read();
			status = 'ready';
		} catch {
			status = 'failed';
		}
	});

	function start(): void {
		on = true;
		// An iPhone has no full screen for a page; there it fills the window
		void document.documentElement.requestFullscreen?.().catch(() => undefined);
	}
	function stop(): void {
		on = false;
		if (document.fullscreenElement) void document.exitFullscreen();
	}
</script>

<svelte:head><title>{m.screen_title()}</title></svelte:head>
<!-- Esc ends the full screen before the page hears of it -->
<svelte:document
	onfullscreenchange={() => {
		if (!document.fullscreenElement) on = false;
	}}
></svelte:document>

<div class="mx-auto max-w-2xl px-4 py-8 font-body">
	<a href={resolve(`groups/${groupId}`)} class="text-sm underline">
		&larr; {recordings[0]?.group.name ?? m.back_button()}
	</a>
	<h1 class="mt-2 font-heading text-3xl font-bold tracking-tight">{m.screen_title()}</h1>
	{#if status === 'loading'}<p class="mt-4 text-gray-600">{m.activity_loading()}</p>
	{:else if status === 'failed'}<p role="alert" class="mt-4 text-red-700">
			{m.collection_failed()}
		</p>
	{:else if shown.length === 0}<p class="mt-4">{m.screen_none()}</p>
	{:else}
		<p class="mt-3">{m.screen_note()}</p>
		<p class="mt-3">{m.screen_leave()}</p>
		<button class="btn btn-main mt-6 text-xl" onclick={start}>
			▶ {m.screen_start()}
		</button>
	{/if}
</div>

{#if on}<EventScreen recordings={shown} onclose={stop} onturn={() => void readAgain()} />{/if}
