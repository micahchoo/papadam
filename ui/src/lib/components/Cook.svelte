<script lang="ts">
	import { onMount } from 'svelte';
	import type { Thing } from '#lib/api.ts';
	import * as m from '#lib/i18n/messages.js';

	/** A recipe for dirty hands: one step fills the screen, and any touch goes on */
	const { thing, onend }: { thing: Thing; onend: () => void } = $props();

	const WAITS = [0, 15, 30, 60, 120];
	let at = $state(0);
	let wait = $state(0);
	let sound = $state<HTMLAudioElement | null>(null);
	const step = $derived(thing.steps[at]);
	const next = (): void => {
		at = Math.min(at + 1, thing.steps.length);
	};

	function say(): void {
		if (!sound) return;
		sound.currentTime = 0;
		void Promise.resolve(sound.play()).catch(() => undefined);
	}
	$effect(() => {
		if (step?.voice && sound) say();
	});

	/** The time runs from the end of the voice, or at once when nobody speaks */
	let timer: ReturnType<typeof setTimeout> | undefined;
	function count(): void {
		clearTimeout(timer);
		if (wait && step) timer = setTimeout(next, wait * 1000);
	}
	$effect(() => {
		if (wait && step && !step.voice) count();
		return () => clearTimeout(timer);
	});

	// The screen must not go dark while the hands are in the dough
	onMount(() => {
		let lock: WakeLockSentinel | null = null;
		const wake = navigator as Partial<Pick<Navigator, 'wakeLock'>>;
		const hold = (): void => {
			if (document.visibilityState !== 'visible') return;
			wake.wakeLock?.request('screen').then(
				(l) => (lock = l),
				() => undefined
			);
		};
		hold();
		document.addEventListener('visibilitychange', hold);
		return () => {
			document.removeEventListener('visibilitychange', hold);
			void lock?.release();
		};
	});
</script>

<div
	class="fixed inset-0 z-50 flex flex-col overflow-y-auto bg-surface font-body"
	role="dialog"
	aria-modal="true"
	aria-label={thing.name}
>
	<div class="flex flex-wrap items-center justify-between gap-3 p-4">
		<button class="btn" onclick={onend}>✕ {m.queue_close()}</button>
		<label class="flex items-center gap-2">
			{m.cook_auto()}
			<select bind:value={wait} class="field">
				{#each WAITS as seconds (seconds)}
					<option value={seconds}>
						{seconds ? m.cook_after({ seconds: String(seconds) }) : m.cook_off()}
					</option>
				{/each}
			</select>
		</label>
	</div>
	{#if step}
		<button class="flex flex-1 flex-col items-center justify-center p-6 text-center" onclick={next}>
			<span class="text-gray-600">
				{m.step_number({ number: String(at + 1), count: String(thing.steps.length) })}
			</span>
			{#if step.picture}
				<img src={step.picture} alt="" class="my-4 max-h-[45vh] rounded-card" />
			{/if}
			<span class="my-4 whitespace-pre-line break-words text-3xl font-semibold">{step.text}</span>
			<span class="text-gray-600">{m.cook_how()}</span>
		</button>
		<div class="flex gap-3 p-4">
			<button class="btn flex-1 py-4" disabled={at === 0} onclick={() => (at -= 1)}>
				&larr; {m.back_button()}
			</button>
			{#if step.voice}
				<button class="btn flex-1 py-4" onclick={say}>🔊 {m.cook_again()}</button>
			{/if}
		</div>
		<audio bind:this={sound} src={step.voice || undefined} onended={count} class="hidden"></audio>
	{:else}
		<div class="flex flex-1 flex-col items-center justify-center gap-6 p-6 text-center">
			<p class="text-3xl font-semibold">{m.cook_done()}</p>
			<button class="btn btn-main" onclick={onend}>{m.back_button()}</button>
		</div>
	{/if}
</div>
