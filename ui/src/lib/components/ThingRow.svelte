<script lang="ts">
	import { resolve } from '$app/paths';
	import type { ShortThing } from '#lib/api.ts';
	import Picture from '#lib/components/Picture.svelte';
	import * as m from '#lib/i18n/messages.js';
	import { THING_KINDS } from '#lib/thing-kinds.ts';

	const { thing }: { thing: ShortThing } = $props();
	let player: HTMLAudioElement | null = null;

	/** A word is heard in the list itself: most people come for that */
	function hear(): void {
		player?.pause();
		player = new Audio(thing.voice);
		void player.play().catch(() => undefined);
	}
</script>

<li class="flex items-center gap-4 border-b border-line py-3 font-body last:border-0">
	{#if thing.voice}
		<button
			class="flex h-16 w-16 shrink-0 items-center justify-center rounded-full bg-brand-primary text-2xl text-white"
			aria-label={m.thing_hear({ name: thing.name })}
			onclick={hear}
		>
			<span aria-hidden="true">▶</span>
		</button>
	{:else}
		<span
			class="flex h-16 w-16 shrink-0 items-center justify-center rounded-full bg-gray-200 text-2xl"
			aria-hidden="true"
		>
			{THING_KINDS[thing.kind].sign}
		</span>
	{/if}
	<a href={resolve(`groups/${thing.group}/things/${thing.uuid}`)} class="group min-w-0 flex-1">
		<span class="block break-words text-lg font-semibold group-hover:underline">{thing.name}</span>
		<span class="line-clamp-2 break-words text-gray-600">{thing.text}</span>
	</a>
	{#if thing.picture}
		<Picture src={thing.picture} alt="" class="h-16 w-16 shrink-0 rounded-xl object-cover" />
	{/if}
</li>
