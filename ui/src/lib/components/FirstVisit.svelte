<script lang="ts">
	import { onDestroy, untrack } from 'svelte';
	import HoldButton from '#lib/components/HoldButton.svelte';
	import { beQuiet, closeGuide, playTune, say } from '#lib/guide.ts';
	import { language } from '#lib/language.ts';
	import { canRecord } from '#lib/recorder.ts';
	import * as m from '#lib/i18n/messages.js';

	const { onend }: { onend: () => void } = $props();

	const STEPS = [
		{ picture: '👂', words: m.guide_listen },
		{ picture: '🎤', words: () => (canRecord() ? m.guide_answer() : m.guide_cannot()) },
		{ picture: '🔴', words: () => m.guide_record({ button: m.upload_title() }) },
		{ picture: '🙂', words: m.guide_end }
	];

	let step = $state(0);
	let silent = $state(false);
	let playing = $state(false);
	let voice = $state('');
	const now = $derived(STEPS[step] ?? STEPS[0]);
	const last = $derived(step === STEPS.length - 1);

	async function speak(): Promise<void> {
		silent = !(await say(now?.words() ?? '', $language));
	}
	$effect(() => {
		void step;
		untrack(() => void speak());
	});

	async function listen(): Promise<void> {
		beQuiet();
		playing = true;
		await playTune().catch(() => undefined);
		playing = false;
	}

	function forget(): void {
		if (voice) URL.revokeObjectURL(voice);
		voice = '';
	}
	onDestroy(() => {
		beQuiet();
		forget();
	});

	function next(): void {
		forget();
		if (!last) {
			step++;
			return;
		}
		closeGuide();
		onend();
	}
</script>

<div class="mx-auto flex max-w-md flex-col gap-5 text-center">
	<p class="text-sm text-gray-600">
		{m.guide_step({ n: String(step + 1), all: String(STEPS.length) })}
	</p>
	<p class="text-8xl" aria-hidden="true">{now?.picture}</p>
	<p class="text-2xl leading-snug" aria-live="polite">{now?.words()}</p>
	{#if silent}
		<p class="text-gray-600">{m.guide_no_voice()}</p>
	{:else}
		<button class="mx-auto min-h-11 px-4 underline" onclick={() => void speak()}>
			<span aria-hidden="true">🔊 </span>{m.guide_say_again()}
		</button>
	{/if}

	{#if step === 0}
		<button
			class="bg-brand-primary px-6 py-6 text-2xl text-white disabled:opacity-60"
			disabled={playing}
			onclick={() => void listen()}
		>
			▶ {m.guide_play()}
		</button>
	{:else if step === 1}
		<HoldButton
			label={m.guide_hold()}
			onstart={() => {
				beQuiet();
				forget();
			}}
			onend={() => undefined}
			onfile={(file: File) => (voice = URL.createObjectURL(file))}
		/>
		{#if voice}
			<div>
				<!-- svelte-ignore a11y_autoplay (only after the person asks to hear it) -->
				<audio controls autoplay src={voice} aria-label={m.guide_play()} class="w-full"></audio>
				<p class="mt-2">{m.guide_heard()}</p>
			</div>
		{/if}
	{/if}
	<button class="border-2 border-gray-900 bg-white px-6 py-4 text-xl font-bold" onclick={next}>
		{last ? m.guide_done() : m.guide_next()} →
	</button>
</div>
