<script lang="ts">
	import HardStory from '#lib/components/HardStory.svelte';
	import Picture from '#lib/components/Picture.svelte';
	import AnnotationMedia from '#lib/components/primitives/AnnotationMedia.svelte';
	import { nameOfStep } from '#lib/exhibit-steps.ts';
	import type { Step } from '#lib/exhibit-steps.ts';
	import * as m from '#lib/i18n/messages.js';

	/** What a part of an exhibit shows and plays, without the tools of its own page */
	const {
		step,
		autoplay = false,
		large = false
	}: { step: Step; autoplay?: boolean; large?: boolean } = $props();

	const r = $derived(step.recording);
	const kind = $derived(r ? r.file_extension.split('/')[0] : step.note?.annotation_type);
	const picture = $derived(
		kind === 'image' ? (r?.upload ?? step.note?.annotation_image) : r?.cover
	);
	const sound = $derived(
		r
			? r.stream_url || r.upload
			: kind === 'video'
				? step.note?.annotation_video
				: step.note?.annotation_audio
	);
	const name = $derived(nameOfStep(step));
</script>

{#if !r && !step.note}
	<p class="text-gray-600">{m.walk_gone()}</p>
{:else}
	<h2 class="break-words font-heading font-bold {large ? 'text-3xl' : 'text-xl'}">{name}</h2>
	{#if r?.speaker}<p class="text-gray-600">{r.speaker}</p>{/if}
	<HardStory warning={r?.warning ?? ''}>
		{#if picture}<Picture
				src={picture}
				alt={name}
				class="mt-3 w-full object-contain {large ? 'max-h-[55vh]' : 'max-h-96'}"
			/>{/if}
		{#if sound && (kind === 'audio' || kind === 'video')}
			<!-- A player begins by itself only when it is new -->
			{#key `${sound}${autoplay}`}<AnnotationMedia
					src={sound}
					mediaType={kind}
					{name}
					{autoplay}
				/>{/key}
		{/if}
	</HardStory>
{/if}
{#if step.block.caption}<p class="mt-3 whitespace-pre-line {large ? 'text-xl' : ''}">
		{step.block.caption}
	</p>{/if}
