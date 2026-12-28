<script lang="ts">
	import { onDestroy } from 'svelte';
	import Recorder from '#lib/components/Recorder.svelte';
	import * as m from '#lib/i18n/messages.js';
	import { canAskPhone, canRecord } from '#lib/recorder.ts';

	/** A photo or a voice that goes with a form. `value` is a new file, '' to take the
	    old one away, or undefined when it stays as it is. */
	let {
		kind,
		label,
		old = '',
		value = $bindable()
	}: {
		kind: 'photo' | 'voice';
		label: string;
		old?: string | undefined;
		value: File | '' | undefined;
	} = $props();

	let shown = $state('');
	$effect(() => {
		const url = value instanceof File ? URL.createObjectURL(value) : value === '' ? '' : old;
		shown = url;
		return () => {
			if (url.startsWith('blob:')) URL.revokeObjectURL(url);
		};
	});
	onDestroy(() => (shown = ''));

	function choose(e: Event): void {
		const input = e.currentTarget as HTMLInputElement;
		const file = input.files?.[0];
		input.value = '';
		if (file) value = file;
	}
</script>

<div class="mb-4" role="group" aria-label={label}>
	{#if kind === 'photo'}
		{#if shown}<img src={shown} alt={label} class="mb-2 max-h-48 rounded-card" />{/if}
		<label class="btn cursor-pointer focus-within:ring">
			{shown ? m.photo_change() : label}
			<input type="file" accept="image/*" class="sr-only" onchange={choose} />
		</label>
	{:else}
		{#if shown}
			<p>{label}</p>
			<audio controls preload="none" src={shown} aria-label={label} class="mb-2 mt-1 w-full"
			></audio>
		{:else if canRecord() || canAskPhone()}
			<p class="mb-1">{label}</p>
			<Recorder soundOnly onrecorded={(file: File) => (value = file)} />
		{:else}
			<label class="block">
				{label}
				<input type="file" accept="audio/*" class="field mt-1 block w-full" onchange={choose} />
			</label>
		{/if}
	{/if}
	{#if shown}
		<button
			type="button"
			class="px-3 py-2 underline"
			onclick={() => (value = old ? '' : undefined)}
		>
			{m.draft_remove()}
		</button>
	{/if}
</div>
