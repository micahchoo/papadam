<script lang="ts">
	import { onDestroy } from 'svelte';
	import { annotations as annoApi } from '$lib/api';
	import type { Annotation } from '$lib/api';
	import { WaitsInOutbox } from '$lib/outbox';
	import { canRecord, problemOf, startRecording } from '$lib/recorder';
	import type { Recording } from '$lib/recorder';
	import { playbackPosition, selectedMediaDuration } from '$lib/stores';
	import * as m from '$lib/i18n/messages';

	interface Props {
		recordingUuid: string;
		/** The note that is answered. The answer then has the place of that note. */
		replyTo?: { id: number; media_target: string };
		/** Where the answer belongs, when it is not the moment of the press */
		target?: string | undefined;
		/** Other fields of the note */
		more?: Record<string, string>;
		onanswer: (note: Annotation) => void;
		/** The player must be silent while the person speaks */
		onstart: () => void;
		onend: () => void;
	}
	const { recordingUuid, replyTo, target, more = {}, onanswer, onstart, onend }: Props = $props();

	/** A shorter press is a tap: the recording then runs until the next tap. */
	const TAP = 500;
	/** The answer belongs to this many seconds from the moment of the press */
	const SPAN = 10;

	let status = $state<'idle' | 'starting' | 'recording' | 'sending'>('idle');
	let recording: Recording | null = null;
	let pressedAt = 0;
	let held = $state(false);
	let error = $state('');
	let unsent = $state.raw<FormData | null>(null);
	let gone = false;

	async function begin(): Promise<void> {
		error = '';
		unsent = null;
		status = 'starting';
		const from = $playbackPosition;
		const to = Math.min(from + SPAN, $selectedMediaDuration ?? Infinity);
		onstart();
		try {
			const started = await startRecording('audio');
			if (gone) return started.cancel();
			recording = started;
		} catch (e) {
			const problem = problemOf(e);
			error =
				problem === 'not_allowed' ? m.record_not_allowed() : problem === 'no_device' ? m.record_no_device() : m.record_failed();
			status = 'idle';
			onend();
			return;
		}
		status = 'recording';
		const file = await recording.finished;
		recording = null;
		onend();
		if (!file) {
			status = 'idle';
			return;
		}
		const form = new FormData();
		form.append('media_reference_id', recordingUuid);
		form.append('annotation_type', 'audio');
		form.append('annotation_text', '');
		form.append('media_target', replyTo?.media_target ?? target ?? `t=${from.toFixed(1)},${to.toFixed(1)}`);
		if (replyTo) form.append('reply_to', String(replyTo.id));
		for (const [name, value] of Object.entries(more)) form.append(name, value);
		form.append('annotation_audio', file);
		await send(form);
	}

	async function send(form: FormData): Promise<void> {
		status = 'sending';
		error = '';
		try {
			onanswer((await annoApi.create(form)).data);
			unsent = null;
		} catch (err) {
			// In the outbox it is safe, and the bar at the top shows it
			unsent = err instanceof WaitsInOutbox ? null : form;
			error = unsent ? m.answer_failed() : '';
		} finally {
			status = 'idle';
		}
	}

	function press(): void {
		if (status === 'recording') {
			recording?.stop();
		} else if (status === 'idle') {
			pressedAt = Date.now();
			held = true;
			void begin();
		}
	}

	function letGo(): void {
		if (!held) return;
		held = false;
		if (Date.now() - pressedAt >= TAP) recording?.stop();
	}

	onDestroy(() => {
		gone = true;
		recording?.cancel();
	});
</script>

{#if canRecord()}
	<div class="my-3 font-body">
		<button
			type="button"
			class="w-full touch-none select-none rounded px-4 py-4 text-lg text-white disabled:opacity-60 {status === 'recording' ? 'bg-red-700' : 'bg-brand-primary'}"
			disabled={status === 'sending'}
			onpointerdown={(e: PointerEvent) => {
				if (e.button !== 0) return;
				(e.currentTarget as HTMLElement).setPointerCapture?.(e.pointerId);
				press();
			}}
			onpointerup={letGo}
			onpointercancel={letGo}
			oncontextmenu={(e: Event) => e.preventDefault()}
			onkeydown={(e: KeyboardEvent) => {
				if (e.key !== ' ' && e.key !== 'Enter') return;
				e.preventDefault();
				if (!e.repeat) press();
			}}
			onkeyup={letGo}
		>
			{#if status === 'sending'}{m.answer_sending()}{:else if status === 'recording'}{held ? m.answer_let_go() : m.answer_tap()}{:else}{replyTo ? m.answer_hold_reply() : m.answer_hold()}{/if}
		</button>
		{#if status === 'recording'}
			<button type="button" class="mt-2 text-sm underline" onclick={() => recording?.cancel()}>{m.answer_discard()}</button>
		{/if}
		{#if error}
			<p role="alert" class="mt-2 text-red-700">
				{error}
				{#if unsent}
					<button type="button" class="underline" onclick={() => { if (unsent) void send(unsent); }}>{m.activity_again()}</button>
				{/if}
			</p>
		{/if}
	</div>
{/if}
