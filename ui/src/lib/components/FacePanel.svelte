<script lang="ts">
	import { onDestroy } from 'svelte';
	import { resolve } from '$app/paths';
	import { archive } from '#lib/api.ts';
	import type { HiddenArea, MediaStore } from '#lib/api.ts';
	import { jobDone } from '#lib/events.ts';
	import * as m from '#lib/i18n/messages.js';
	import { clock } from '#lib/clock.ts';
	import { spotBetween } from '#lib/spot.ts';

	const {
		recording,
		onchange
	}: {
		recording: MediaStore;
		onchange: (recording: MediaStore) => void;
	} = $props();

	const video = $derived(recording.file_extension.startsWith('video/'));
	let areas = $state<HiddenArea[]>([]);
	let drawn = $state<HiddenArea | null>(null);
	// The old name can tell who it is, so it is not the suggestion
	// svelte-ignore state_referenced_locally
	let name = $state(m.faces_name_default({ group: recording.group.name }));
	let close = $state(true);
	let work = $state<'idle' | 'busy' | 'failed'>('idle');
	let made = $state('');
	let open = $state(false);
	let now = $state(0);
	let length = $state(0);

	const gone = new AbortController();
	onDestroy(() => gone.abort());

	let from: { x: number; y: number } | null = null;
	function place(e: PointerEvent): { x: number; y: number; shape: number } {
		const box = (e.currentTarget as HTMLElement).getBoundingClientRect();
		return {
			x: ((e.clientX - box.left) / box.width) * 100,
			y: ((e.clientY - box.top) / box.height) * 100,
			shape: box.width / box.height || 1
		};
	}
	function down(e: PointerEvent): void {
		(e.currentTarget as HTMLElement).setPointerCapture?.(e.pointerId);
		from = place(e);
	}
	function move(e: PointerEvent): void {
		if (!from) return;
		const to = place(e);
		drawn = spotBetween(from, to, to.shape);
	}
	function up(e: PointerEvent): void {
		move(e);
		if (drawn) areas.push(drawn);
		from = drawn = null;
	}

	const shows = (a: HiddenArea): boolean =>
		!video || ((a.start ?? 0) <= now && now <= (a.end ?? Infinity));
	const wrong = (a: HiddenArea): boolean => a.end !== undefined && a.end <= (a.start ?? 0);

	async function hide(e: SubmitEvent): Promise<void> {
		e.preventDefault();
		work = 'busy';
		made = '';
		try {
			const { data } = await archive.hideFaces(recording.uuid, name, close, areas);
			if (close) onchange((await archive.get(recording.uuid)).data);
			const good = await jobDone(data.job_id, gone.signal);
			work = good ? 'idle' : 'failed';
			if (good) made = data.uuid;
		} catch {
			work = 'failed';
		}
	}
	const small = 'border border-gray-900 px-3 py-2';
</script>

<details class="my-3 font-body" bind:open>
	<summary class="cursor-pointer py-1">{m.faces_title()}</summary>
	{#if open}
		<form class="mt-2 border-l-2 border-gray-300 pl-4" onsubmit={(e: SubmitEvent) => void hide(e)}>
			<p>{m.faces_note()}</p>
			{#if video}<p class="mt-1">{m.faces_video_note()}</p>{/if}
			<div class="relative mt-3 inline-block max-w-full select-none">
				{#if video}
					<video
						src={recording.upload}
						muted
						playsinline
						preload="metadata"
						bind:currentTime={now}
						bind:duration={length}
						class="block max-h-[70vh] max-w-full"
					></video>
				{:else}<img
						src={recording.upload}
						alt={recording.name}
						draggable="false"
						class="block max-h-[70vh] max-w-full"
					/>{/if}
				{#each areas as area, i (area)}
					{#if shows(area)}
						<span
							class="absolute flex items-center justify-center bg-gray-900 text-white"
							style="left:{area.x}%;top:{area.y}%;width:{area.w}%;height:{area.h}%"
						>
							{i + 1}
						</span>
					{/if}
				{/each}
				{#if drawn}<span
						class="absolute bg-gray-900/70"
						style="left:{drawn.x}%;top:{drawn.y}%;width:{drawn.w}%;height:{drawn.h}%"
					></span>{/if}
				<div
					role="application"
					aria-label={m.faces_area()}
					class="absolute inset-0 cursor-crosshair touch-none"
					onpointerdown={down}
					onpointermove={move}
					onpointerup={up}
					onpointercancel={() => (from = drawn = null)}
				></div>
			</div>
			{#if video}
				<label class="mt-2 flex items-center gap-3">
					<span class="w-12 shrink-0">{clock(now)}</span><input
						type="range"
						min="0"
						max={length || 0}
						step="0.1"
						bind:value={now}
						aria-label={m.faces_time()}
						class="h-11 w-full"
					/>
				</label>
			{/if}
			<ol class="my-3 space-y-3">
				{#each areas as area, i (area)}
					<li class="flex flex-wrap items-center gap-2">
						<span class="font-bold">{m.faces_one({ n: String(i + 1) })}</span>
						{#if video}
							<span class={wrong(area) ? 'text-red-700' : ''}>
								{area.start === undefined && area.end === undefined
									? m.faces_whole()
									: `${clock(area.start ?? 0)} – ${area.end === undefined ? '…' : clock(area.end)}`}
							</span>

							<button type="button" class={small} onclick={() => (area.start = now)}>
								{m.faces_from()}
							</button>

							<button type="button" class={small} onclick={() => (area.end = now)}>
								{m.faces_until()}
							</button>
						{/if}
						<button
							type="button"
							class="px-2 py-2 text-red-700 underline"
							onclick={() => areas.splice(i, 1)}
						>
							{m.faces_remove()}
						</button>
					</li>
				{/each}
			</ol>
			<label class="block">
				{m.faces_name()}<input
					bind:value={name}
					required
					maxlength="300"
					class="mt-1 w-full border border-gray-400 px-3 py-2"
				/>
			</label>
			<label class="mt-2 flex items-center gap-2 py-1">
				<input type="checkbox" bind:checked={close} class="h-5 w-5" />
				{m.hide_close()}
			</label>
			<button
				class="mt-2 bg-brand-primary px-5 py-3 text-white disabled:opacity-50"
				disabled={work === 'busy' || areas.length === 0 || areas.some(wrong) || !name.trim()}
			>
				{m.faces_do()}
			</button>

			{#if work === 'busy'}
				<p role="status" class="mt-2">{m.sound_working()}</p>
			{/if}

			{#if work === 'failed'}
				<p role="alert" class="mt-2 text-red-700">{m.sound_failed()}</p>
			{/if}

			{#if made}
				<p role="status" class="mt-2">
					✓

					<a
						class="font-bold underline"
						href={resolve(`groups/${recording.group.id}/media/${made}`)}
					>
						{m.faces_ready()}
					</a>
				</p>
			{/if}
		</form>
	{/if}
</details>
