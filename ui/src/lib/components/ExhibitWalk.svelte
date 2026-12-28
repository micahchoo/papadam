<script lang="ts">
	import type { Exhibit } from '#lib/api.ts';
	import ItemView from '#lib/components/ItemView.svelte';
	import type { Step } from '#lib/exhibit-steps.ts';
	import * as m from '#lib/i18n/messages.js';

	const { exhibit, steps, onclose }: { exhibit: Exhibit; steps: Step[]; onclose: () => void } =
		$props();

	/** 0 is the title */
	let at = $state(0);
	/** The guide has spoken here, so the recording may begin */
	let told = $state(false);
	const step = $derived(steps[at - 1]);
	const story = $derived(step ? step.block.story : exhibit.story);
	const last = $derived(at === steps.length);

	function go(to: number): void {
		if (to < 0 || to > steps.length) return;
		at = to;
		told = false;
	}
	/** Two voices at once are none */
	function alone(e: Event): void {
		for (const other of (e.currentTarget as HTMLElement).querySelectorAll('audio, video')) {
			if (other !== e.target && other instanceof HTMLMediaElement) other.pause();
		}
	}
	function key(e: KeyboardEvent): void {
		// The arrows also move in a player
		if (e.target instanceof HTMLMediaElement) return;
		if (e.key === 'ArrowRight') go(at + 1);
		if (e.key === 'ArrowLeft') go(at - 1);
		if (e.key === 'Escape') onclose();
	}
</script>

<svelte:window onkeydown={key} />

<div class="fixed inset-0 z-[60] flex flex-col bg-[var(--scheme-bg,#faf8f5)] font-body">
	<div class="flex items-center gap-4 px-4 py-2">
		<progress
			max={steps.length}
			value={at}
			class="h-2 flex-1"
			aria-label={m.walk_step({ n: String(at), all: String(steps.length) })}
		></progress>
		<button class="min-h-11 px-3 underline" onclick={onclose}>{m.walk_leave()} ×</button>
	</div>
	<div class="flex-1 overflow-y-auto px-4" onplaycapture={alone}>
		{#key at}
			<div class="mx-auto max-w-3xl py-4">
				{#if story}
					<p class="mb-1 text-sm text-gray-600">{m.walk_guide()}</p>
					<!-- svelte-ignore a11y_autoplay (only after the person asks to hear it) -->
					<audio
						controls
						autoplay
						src={story}
						aria-label={m.walk_guide()}
						class="mb-5 w-full"
						onended={() => (told = true)}
					></audio>
				{/if}
				{#if step}
					<ItemView {step} large autoplay={told || !story} />
				{:else}
					<h1 class="break-words font-heading text-5xl font-black">{exhibit.title}</h1>
					<p class="mt-4 whitespace-pre-line text-xl">{exhibit.description}</p>
				{/if}
			</div>
		{/key}
	</div>
	<div class="grid grid-cols-2 gap-3 border-t border-gray-300 p-3">
		<button
			class="border border-gray-900 bg-white py-4 text-lg disabled:opacity-30"
			disabled={at === 0}
			onclick={() => go(at - 1)}
		>
			← {m.walk_back()}
		</button>
		{#if last}
			<button class="bg-brand-primary py-4 text-lg text-white" onclick={onclose}>
				{m.walk_leave()}
			</button>
		{:else}
			<button class="bg-brand-primary py-4 text-lg text-white" onclick={() => go(at + 1)}>
				{m.walk_next()} →
			</button>
		{/if}
	</div>
</div>
