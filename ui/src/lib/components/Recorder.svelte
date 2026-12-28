<script lang="ts">
	import { onDestroy } from 'svelte';
	import { adviceFor, canAskPhone, canRecord, problemOf, startRecording } from '#lib/recorder.ts';
	import type { Recording, RecordingKind, RecordingProblem } from '#lib/recorder.ts';
	import * as m from '#lib/i18n/messages.js';
	import { whileWorking } from '#lib/shared-phone.ts';

	const {
		onrecorded,
		soundOnly = false
	}: { onrecorded: (file: File) => void; soundOnly?: boolean } = $props();

	let recording = $state.raw<Recording | null>(null);
	let kind = $state<RecordingKind>('audio');
	let starting = $state(false);
	let seconds = $state(0);
	let paused = $state(false);
	/** How loud it is now, 0 to 1 */
	let loud = $state<number | null>(null);
	let peaks = $state<number[]>([]);
	const advice = $derived(adviceFor(peaks));
	let problem = $state<RecordingProblem | null>(null);
	let gone = false;

	function fromPhone(e: Event): void {
		const input = e.currentTarget as HTMLInputElement;
		const file = input.files?.[0];
		input.value = '';
		if (file) onrecorded(file);
	}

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
		paused = false;
		peaks = [];
		let recorded = 0;
		let last = Date.now();
		const clock = setInterval(() => {
			const now = Date.now();
			if (!paused) recorded += now - last;
			last = now;
			seconds = Math.floor(recorded / 1000);
			loud = paused ? null : (recording?.peak() ?? null);
			if (loud !== null) peaks = [...peaks.slice(-40), loud];
		}, 200);
		const file = await whileWorking(recording.finished);
		clearInterval(clock);
		recording = null;
		if (file) onrecorded(file);
	}

	function pauseOrGoOn(): void {
		if (paused) recording?.resume();
		else recording?.pause();
		paused = !paused;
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
	const clockText = $derived(
		`${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, '0')}`
	);
</script>

{#if canRecord()}
	<div class="mb-4 w-full">
		{#if recording}
			{#if kind === 'video'}
				<video
					srcObject={recording.stream}
					autoplay
					muted
					playsinline
					class="mb-2 w-full rounded bg-black"
				></video>
			{/if}
			<button
				type="button"
				class="flex w-full items-center justify-center gap-3 rounded-card bg-red-700 px-4 py-5 text-lg text-white"
				onclick={() => recording?.stop()}
			>
				<span class="h-5 w-5 bg-white" aria-hidden="true"></span>
				{m.record_stop()} <span class="tabular-nums">{clockText}</span>
			</button>
			<button
				type="button"
				class="mt-2 w-full rounded rounded-card border border-line px-4 py-3 text-lg"
				onclick={pauseOrGoOn}
			>
				{paused ? m.record_go_on() : m.record_pause()}
			</button>
			{#if loud !== null}
				<div class="mt-2 h-3 w-full bg-gray-200" aria-hidden="true">
					<div
						class="h-3 {advice === 'loud' ? 'bg-red-700' : 'bg-green-700'}"
						style:width="{Math.round(loud * 100)}%"
					></div>
				</div>
			{/if}
			<p role="status" class="mt-1 min-h-6">
				{#if paused}{m.record_paused()}{:else if advice === 'quiet'}{m.record_too_quiet()}{:else if advice === 'loud'}{m.record_too_loud()}{/if}
			</p>
		{:else}
			<div class="flex gap-2">
				<button
					type="button"
					class="flex flex-1 items-center justify-center gap-3 rounded-card border border-line bg-surface px-3 py-6 text-lg font-semibold disabled:opacity-50"
					disabled={starting}
					onclick={() => void start('audio')}
				>
					<span class="h-8 w-8 shrink-0 rounded-full bg-red-700" aria-hidden="true"
					></span>{m.record_audio()}
				</button>
				{#if !soundOnly}<button
						type="button"
						class="rounded-card border border-line bg-surface px-4 py-5 disabled:opacity-50"
						disabled={starting}
						onclick={() => void start('video')}
					>
						{m.record_video()}
					</button>{/if}
			</div>
		{/if}
		{#if problem}<p role="alert" class="mt-2 text-sm text-red-700">{PROBLEMS[problem]()}</p>{/if}
	</div>
{:else if canAskPhone()}
	<div class="mb-4 flex w-full gap-2">
		<label
			class="flex flex-1 cursor-pointer items-center justify-center gap-3 rounded-card border border-line bg-surface px-3 py-6 text-lg font-semibold focus-within:ring"
		>
			<span class="h-8 w-8 shrink-0 rounded-full bg-red-700" aria-hidden="true"
			></span>{m.record_audio()}
			<input type="file" accept="audio/*" capture class="sr-only" onchange={fromPhone} />
		</label>
		{#if !soundOnly}<label
				class="cursor-pointer rounded-card border border-line bg-surface px-4 py-5 focus-within:ring"
			>
				{m.record_video()}
				<input
					type="file"
					accept="video/*"
					capture="environment"
					class="sr-only"
					onchange={fromPhone}
				/>
			</label>{/if}
	</div>
{/if}
