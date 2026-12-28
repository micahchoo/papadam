<script lang="ts">
	import type { Annotation, MediaStore } from '#lib/api.ts';
	import { clock } from '#lib/clock.ts';
	import HoldToAnswer from '#lib/components/HoldToAnswer.svelte';
	import LanguageField from '#lib/components/LanguageField.svelte';
	import * as m from '#lib/i18n/messages.js';
	import { partOf, targetText } from '#lib/note-time.ts';
	import type { TimePart } from '#lib/note-time.ts';
	import { playbackPosition } from '#lib/stores.ts';

	/** Sentence by sentence: listen, stop, say it, and go on behind it */
	const {
		recording,
		notes,
		onadd,
		onlisten,
		onstop,
		onhear
	}: {
		recording: MediaStore;
		notes: Annotation[];
		onadd: (note: Annotation) => void;
		onlisten: (from: number) => void;
		onstop: () => void;
		onhear: (part: TimePart) => void;
	} = $props();

	let as = $state<'slow' | 'translation'>('slow');
	let language = $state('');
	let step = $state<'ready' | 'listening' | 'speaking'>('ready');
	let to = $state(0);
	/** Behind a sentence that nobody can say, or that needs no voice */
	let skipped = $state(0);

	const said = $derived(
		notes.filter(
			(n) => n.said_again === as && (as === 'slow' || (n.said_in ?? '') === language.trim())
		)
	);
	/** So that a person can stop today and go on tomorrow, or somebody else can */
	const from = $derived(Math.max(skipped, 0, ...said.map((n) => partOf(n.media_target)?.[1] ?? 0)));

	function stop(): void {
		onstop();
		to = $playbackPosition;
		step = to - from > 0.5 ? 'speaking' : 'ready';
	}
</script>

<details class="font-body">
	<summary>{m.again_title()}</summary>
	<div class="mb-3 flex flex-wrap gap-2" role="radiogroup" aria-label={m.again_title()}>
		{#each [{ value: 'slow', name: m.again_slow() }, { value: 'translation', name: m.again_other() }] as choice (choice.value)}
			<label class="btn cursor-pointer">
				<input
					type="radio"
					bind:group={as}
					value={choice.value}
					onchange={() => {
						step = 'ready';
						skipped = 0;
					}}
					class="h-5 w-5"
				/>
				{choice.name}
			</label>
		{/each}
	</div>
	{#if as === 'translation'}
		<LanguageField bind:value={language} groupId={recording.group.id} label={m.again_language()} />
	{/if}
	{#if as === 'slow' || language.trim()}
		{#if said.length}
			<p role="status" class="mb-3">
				{m.again_count({ count: String(said.length), time: clock(from) })}
			</p>
		{/if}
		{#if step === 'ready'}
			<button
				class="btn btn-main"
				onclick={() => {
					onlisten(from);
					step = 'listening';
				}}
			>
				▶ {m.again_listen({ time: clock(from) })}
			</button>
		{:else if step === 'listening'}
			<button class="btn btn-main" onclick={stop}>■ {m.again_stop()}</button>
		{:else}
			<HoldToAnswer
				recordingUuid={recording.uuid}
				target={targetText([from, to])}
				label={m.again_say()}
				more={{ said_again: as, said_in: as === 'translation' ? language.trim() : '' }}
				onstart={onstop}
				onend={() => undefined}
				onanswer={(note: Annotation) => {
					onadd(note);
					step = 'ready';
				}}
			/>
			<div class="mt-2 flex flex-wrap gap-3">
				<button class="btn" onclick={() => onhear([from, to])}>▶ {m.again_hear()}</button>
				<button
					class="px-3 py-2 underline"
					onclick={() => {
						skipped = to;
						step = 'ready';
					}}
				>
					{m.again_skip()}
				</button>
			</div>
		{/if}
	{/if}
</details>
