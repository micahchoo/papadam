<script lang="ts">
	import { annotations as annoApi } from '#lib/api.ts';
	import type { Annotation } from '#lib/api.ts';
	import HoldButton from '#lib/components/HoldButton.svelte';
	import { WaitsInOutbox } from '#lib/outbox.ts';
	import { playbackPosition, selectedMediaDuration } from '#lib/stores.ts';
	import * as m from '#lib/i18n/messages.js';

	interface Props {
		recordingUuid: string;
		/** The note that is answered. The answer then has the place of that note. */
		replyTo?: { id: number; media_target: string };
		/** Where the answer belongs, when it is not the moment of the press */
		target?: string | undefined;
		label?: string;
		/** Other fields of the note */
		more?: Record<string, string>;
		onanswer: (note: Annotation) => void;
		/** The player must be silent while the person speaks */
		onstart: () => void;
		onend: () => void;
	}
	const {
		recordingUuid,
		replyTo,
		target,
		label,
		more = {},
		onanswer,
		onstart,
		onend
	}: Props = $props();

	/** The answer belongs to this many seconds from the moment of the press */
	const SPAN = 10;

	let sending = $state(false);
	let unsent = $state.raw<FormData | null>(null);
	let place = '';

	function begin(): void {
		unsent = null;
		const from = $playbackPosition;
		const to = Math.min(from + SPAN, $selectedMediaDuration ?? Infinity);
		place = `t=${from.toFixed(1)},${to.toFixed(1)}`;
		onstart();
	}

	function answer(file: File): void {
		const form = new FormData();
		form.append('media_reference_id', recordingUuid);
		form.append('annotation_type', 'audio');
		form.append('annotation_text', '');
		form.append('media_target', replyTo?.media_target ?? target ?? place);
		if (replyTo) form.append('reply_to', String(replyTo.id));
		for (const [name, value] of Object.entries(more)) form.append(name, value);
		form.append('annotation_audio', file);
		void send(form);
	}

	async function send(form: FormData): Promise<void> {
		sending = true;
		unsent = null;
		try {
			onanswer((await annoApi.create(form)).data);
		} catch (err) {
			// In the outbox it is safe, and the bar at the top shows it
			unsent = err instanceof WaitsInOutbox ? null : form;
		} finally {
			sending = false;
		}
	}
</script>

<HoldButton
	label={label ?? (replyTo ? m.answer_hold_reply() : m.answer_hold())}
	{sending}
	onstart={begin}
	{onend}
	onfile={answer}
>
	{#if unsent}
		<p role="alert" class="mt-2 text-red-700">
			{m.answer_failed()}
			<button
				type="button"
				class="underline"
				onclick={() => {
					if (unsent) void send(unsent);
				}}
			>
				{m.activity_again()}
			</button>
		</p>
	{/if}
</HoldButton>
