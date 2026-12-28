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
	const shown = $derived(
		recordings.filter(
			(r) => r.is_public && r.group.is_public && !r.warning && (r.upload || r.stream_url)
		)
	);

	onMount(async () => {
		try {
			recordings = await allRecordings(groupId);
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
	<h1 class="mt-2 font-heading text-3xl font-black tracking-tight">{m.screen_title()}</h1>
	{#if status === 'loading'}<p class="mt-4 text-gray-600">{m.activity_loading()}</p>
	{:else if status === 'failed'}<p role="alert" class="mt-4 text-red-700">
			{m.collection_failed()}
		</p>
	{:else if shown.length === 0}<p class="mt-4">{m.screen_none()}</p>
	{:else}
		<p class="mt-3">{m.screen_note()}</p>
		<p class="mt-3">{m.screen_leave()}</p>
		<button class="mt-6 bg-brand-primary px-8 py-5 text-xl text-white" onclick={start}>
			▶ {m.screen_start()}
		</button>
	{/if}
</div>

{#if on}<EventScreen recordings={shown} onclose={stop} />{/if}
