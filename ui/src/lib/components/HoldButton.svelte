<script lang="ts">
	import { onDestroy } from 'svelte';
	import type { Snippet } from 'svelte';
	import { canRecord, problemOf, startRecording } from '#lib/recorder.ts';
	import type { Recording } from '#lib/recorder.ts';
	import * as m from '#lib/i18n/messages.js';

	interface Props {
		label: string;
		/** Something is being sent: not now */
		sending?: boolean;
		/** Other things must be silent while the person speaks */
		onstart: () => void;
		onend: () => void;
		onfile: (file: File) => void;
		/** Below the button, when it does not record */
		children?: Snippet;
	}
	const { label, sending = false, onstart, onend, onfile, children }: Props = $props();

	/** A shorter press is a tap: the recording then runs until the next tap. */
	const TAP = 500;

	let status = $state<'idle' | 'starting' | 'recording'>('idle');
	let recording: Recording | null = null;
	let pressedAt = 0;
	let held = $state(false);
	let error = $state('');
	let gone = false;

	async function begin(): Promise<void> {
		error = '';
		status = 'starting';
		onstart();
		try {
			const started = await startRecording('audio');
			if (gone) return started.cancel();
			recording = started;
		} catch (e) {
			const problem = problemOf(e);
			error =
				problem === 'not_allowed'
					? m.record_not_allowed()
					: problem === 'no_device'
						? m.record_no_device()
						: m.record_failed();
			status = 'idle';
			onend();
			return;
		}
		status = 'recording';
		const file = await recording.finished;
		recording = null;
		status = 'idle';
		onend();
		if (file) onfile(file);
	}

	function press(): void {
		if (status === 'recording') {
			recording?.stop();
		} else if (status === 'idle' && !sending) {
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
			class="flex w-full touch-none select-none items-center justify-center gap-3 rounded-card border px-4 py-4 text-lg font-semibold disabled:opacity-60 {status ===
			'recording'
				? 'border-red-700 bg-red-700 text-white'
				: 'border-line bg-surface'}"
			disabled={sending}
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
			{#if status === 'idle' && !sending}<span
					class="h-5 w-5 shrink-0 rounded-full bg-red-700"
					aria-hidden="true"
				></span>{/if}
			{#if sending}{m.answer_sending()}{:else if status === 'recording'}{held
					? m.answer_let_go()
					: m.answer_tap()}{:else}{label}{/if}
		</button>
		{#if status === 'recording'}
			<button type="button" class="mt-2 text-sm underline" onclick={() => recording?.cancel()}>
				{m.answer_discard()}
			</button>
		{/if}
		{#if error}<p role="alert" class="mt-2 text-red-700">{error}</p>{/if}
		{#if status === 'idle'}{@render children?.()}{/if}
	</div>
{/if}
