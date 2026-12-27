<script lang="ts">
	import { onDestroy } from 'svelte';
	import { canRecord, problemOf, startRecording } from '$lib/recorder';
	import type { Recording, RecordingKind, RecordingProblem } from '$lib/recorder';
	import * as m from '$lib/i18n/messages';

	const { onrecorded }: { onrecorded: (file: File) => void } = $props();

	let recording = $state.raw<Recording | null>(null);
	let kind = $state<RecordingKind>('audio');
	let starting = $state(false);
	let seconds = $state(0);
	let problem = $state<RecordingProblem | null>(null);
	let gone = false;

	async function start(wanted: RecordingKind): Promise<void> {
		problem = null;
		starting = true;
		kind = wanted;
		try {
			const started = await startRecording(wanted);
			// The window closed while the browser asked for permission
			if (gone) return started.cancel();
			recording = started;
		} catch (error) {
			problem = problemOf(error);
			return;
		} finally {
			starting = false;
		}
		seconds = 0;
		const began = Date.now();
		const clock = setInterval(() => (seconds = Math.floor((Date.now() - began) / 1000)), 250);
		const file = await recording.finished;
		clearInterval(clock);
		recording = null;
		if (file) onrecorded(file);
	}

	onDestroy(() => {
		gone = true;
		recording?.cancel();
	});

	const PROBLEMS = {
		not_allowed: m.record_not_allowed,
		no_device: m.record_no_device,
		failed: m.record_failed
	};
	const clockText = $derived(`${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, '0')}`);
</script>

{#if canRecord()}
	<div class="mb-4 w-full">
		{#if recording}
			{#if kind === 'video'}
				<video srcObject={recording.stream} autoplay muted playsinline class="mb-2 w-full rounded bg-black"></video>
			{/if}
			<button
				type="button"
				class="flex w-full items-center justify-center gap-3 rounded bg-red-700 px-4 py-5 text-lg text-white"
				onclick={() => recording?.stop()}
			>
				<span class="h-5 w-5 bg-white" aria-hidden="true"></span>
				{m.record_stop()} <span class="tabular-nums">{clockText}</span>
			</button>
		{:else}
			<div class="flex gap-2">
				<button
					type="button"
					class="flex flex-1 items-center justify-center gap-3 rounded border-2 border-red-700 px-3 py-5 text-lg disabled:opacity-50"
					disabled={starting}
					onclick={() => void start('audio')}
				>
					<span class="h-5 w-5 rounded-full bg-red-700" aria-hidden="true"></span>{m.record_audio()}
				</button>
				<button
					type="button"
					class="rounded border-2 border-gray-400 px-3 py-5 disabled:opacity-50"
					disabled={starting}
					onclick={() => void start('video')}
				>{m.record_video()}</button>
			</div>
		{/if}
		{#if problem}<p role="alert" class="mt-2 text-sm text-red-700">{PROBLEMS[problem]()}</p>{/if}
	</div>
{/if}
