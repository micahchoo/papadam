<script lang="ts">
	import { onMount } from 'svelte';
	import type { Attachment } from 'svelte/attachments';
	import type { MediaStore } from '#lib/api.ts';
	import { attachHls } from '#lib/hls.ts';
	import { follow, startOf } from '#lib/in-step.ts';
	import { resolve } from '$app/paths';
	import * as m from '#lib/i18n/messages.js';

	const { first, second }: { first: MediaStore; second: MediaStore } = $props();

	type Heard = 'first' | 'second' | 'both';
	const HEARD: [Heard, () => string][] = [
		['first', m.compare_first],
		['second', m.compare_second],
		['both', m.compare_both]
	];

	let leader = $state<HTMLMediaElement>();
	let follower = $state<HTMLMediaElement>();
	let ahead = $state(0);
	let together = $state(false);
	let heard = $state<Heard>('first');
	let linedUp = $state(false);

	const stream =
		(r: MediaStore): Attachment<HTMLMediaElement> =>
		(el) => {
			const handle = attachHls(el, r.stream_url || (r.upload ?? ''));
			return handle.destroy;
		};

	onMount(() => {
		const clock = setInterval(() => {
			if (!together || !leader || !follower) return;
			follow(leader, follower, ahead);
			if (leader.ended && follower.paused) together = false;
		}, 200);
		return () => clearInterval(clock);
	});

	function play(): void {
		if (!leader || !follower) return;
		together = true;
		void leader.play().catch(() => (together = false));
		// Now, because a browser allows it only right after a touch
		if (leader.currentTime + ahead >= 0) void follower.play().catch(() => undefined);
	}
	function stop(): void {
		together = false;
		leader?.pause();
		follower?.pause();
	}
	function fromStart(): void {
		if (leader) leader.currentTime = 0;
		if (follower) follower.currentTime = startOf(-ahead);
		play();
	}
	function lineUp(): void {
		if (!leader || !follower) return;
		stop();
		ahead = follower.currentTime - leader.currentTime;
		linedUp = true;
	}
</script>

{#snippet side(
	r: MediaStore,
	title: string,
	muted: boolean,
	load: Attachment<HTMLMediaElement>,
	which: 'leader' | 'follower'
)}
	<section class="min-w-0 border-t-4 border-gray-900 pt-3">
		<p class="text-sm font-bold uppercase text-gray-600">{title}</p>
		<h2 class="break-words font-heading text-xl font-bold">
			<a class="hover:underline" href={resolve(`groups/${r.group.id}/media/${r.uuid}`)}>
				{r.name}
			</a>
		</h2>
		<p class="mb-2 text-sm text-gray-600">{r.speaker ? `${r.speaker} · ` : ''}{r.group.name}</p>
		{#if r.file_extension.startsWith('video/')}
			{#if which === 'leader'}
				<video
					bind:this={leader}
					{@attach load}
					controls
					playsinline
					{muted}
					class="w-full bg-black"
				>
					<track kind="captions" />
				</video>
			{:else}
				<video
					bind:this={follower}
					{@attach load}
					controls
					playsinline
					{muted}
					class="w-full bg-black"
				>
					<track kind="captions" />
				</video>
			{/if}
		{:else if which === 'leader'}
			<audio bind:this={leader} {@attach load} controls {muted} class="w-full"></audio>
		{:else}
			<audio bind:this={follower} {@attach load} controls {muted} class="w-full"></audio>
		{/if}
	</section>
{/snippet}

<div class="grid gap-6 md:grid-cols-2">
	{@render side(first, m.compare_first(), together && heard === 'second', stream(first), 'leader')}
	{@render side(
		second,
		m.compare_second(),
		together && heard === 'first',
		stream(second),
		'follower'
	)}
</div>

<div class="mt-6 flex flex-wrap gap-3">
	{#if together}
		<button class="grow bg-brand-primary px-6 py-4 text-lg text-white" onclick={stop}>
			⏸ {m.compare_stop()}
		</button>
	{:else}
		<button class="grow bg-brand-primary px-6 py-4 text-lg text-white" onclick={play}>
			▶ {m.compare_play()}
		</button>
	{/if}
	<button class="border border-gray-900 px-6 py-4" onclick={fromStart}>{m.compare_start()}</button>
</div>

<fieldset class="mt-5">
	<legend class="mb-1">{m.compare_hear()}</legend>
	<div class="grid grid-cols-3">
		{#each HEARD as [which, name] (which)}
			<button
				class="border border-gray-900 px-2 py-3 {heard === which
					? 'bg-gray-900 text-white'
					: 'bg-white'}"
				aria-pressed={heard === which}
				onclick={() => (heard = which)}
			>
				{name()}
			</button>
		{/each}
	</div>
</fieldset>

<div class="mt-6">
	<button class="border border-gray-900 px-4 py-3" onclick={lineUp}>⇄ {m.compare_line_up()}</button>
	{#if linedUp}<span role="status" class="ml-2 font-bold">✓ {m.compare_lined_up()}</span>{/if}
	<p class="mt-1 text-sm text-gray-600">{m.compare_line_up_note()}</p>
</div>
