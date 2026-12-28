<script lang="ts">
	import { archive } from '#lib/api.ts';
	import type { Chapter, MediaStore } from '#lib/api.ts';
	import PictureGrid from '#lib/components/PictureGrid.svelte';
	import { clock } from '#lib/clock.ts';
	import * as m from '#lib/i18n/messages.js';
	import { playbackPosition } from '#lib/stores.ts';

	interface Props {
		recording: MediaStore;
		canEdit: boolean;
		onseek: (seconds: number) => void;
		onchange: (recording: MediaStore) => void;
	}
	const { recording, canEdit, onseek, onchange }: Props = $props();

	// svelte-ignore state_referenced_locally
	let chapters = $state<Chapter[]>(recording.chapters ?? []);
	/** The new one: its time is fixed when the person starts to write */
	let start = $state<number | null>(null);
	let name = $state('');
	let picture = $state('');
	let busy = $state(false);
	let failed = $state(false);

	const now = $derived(chapters.findLastIndex((c) => c.start <= $playbackPosition));

	/** Where a part starts already, this opens it, so that none is lost */
	function begin(): void {
		const at = Math.round($playbackPosition * 10) / 10;
		const here = chapters.find((c) => c.start === at);
		start = at;
		name = here?.name ?? '';
		picture = here?.picture ?? '';
	}

	async function store(next: Chapter[]): Promise<void> {
		busy = true;
		failed = false;
		try {
			const { data } = await archive.setChapters(recording.uuid, next);
			chapters = data.chapters ?? [];
			onchange(data);
			start = null;
			name = '';
			picture = '';
		} catch {
			failed = true;
		} finally {
			busy = false;
		}
	}

	function add(e: SubmitEvent): void {
		e.preventDefault();
		if (start === null || !name.trim()) return;
		const at = start;
		void store([...chapters.filter((c) => c.start !== at), { start: at, name, picture }]);
	}
</script>

{#if chapters.length || canEdit}
	<section class="my-4 font-body">
		{#if chapters.length}
			<h2 class="font-heading text-lg font-bold">{m.chapters_title()}</h2>
			<ol class="mt-2 border-t border-gray-300">
				{#each chapters as c, i (c.start)}
					<li
						class="flex items-center border-b border-gray-300 {i === now
							? 'bg-gray-200 font-bold'
							: ''}"
					>
						<button
							class="flex min-w-0 grow items-center gap-3 px-2 py-3 text-left hover:bg-gray-100"
							aria-current={i === now ? 'true' : undefined}
							onclick={() => onseek(c.start)}
						>
							<span class="w-10 shrink-0 text-center text-3xl leading-none" aria-hidden="true">
								{c.picture || '▸'}
							</span>
							<span class="min-w-0 grow break-words">{c.name}</span>
							<span class="shrink-0 text-sm text-gray-600">{clock(c.start)}</span>
						</button>
						{#if canEdit}
							<button
								class="h-11 w-11 shrink-0 text-gray-600 hover:text-red-700"
								disabled={busy}
								aria-label={m.chapters_remove({ name: c.name })}
								onclick={() => void store(chapters.filter((other) => other !== c))}
							>
								×
							</button>
						{/if}
					</li>
				{/each}
			</ol>
		{/if}
		{#if canEdit}
			{#if start === null}
				<button
					class="mt-2 border border-gray-400 px-3 py-2 text-sm hover:bg-gray-100"
					onclick={begin}
				>
					{m.chapters_new({ time: clock($playbackPosition) })}
				</button>
			{:else}
				<form class="mt-3 border border-gray-400 p-3" onsubmit={add}>
					<label class="block">
						{m.chapters_name()} ({clock(start)})
						<!-- svelte-ignore a11y_autofocus -->
						<input
							bind:value={name}
							maxlength="100"
							required
							autofocus
							class="mt-1 w-full border border-gray-400 px-3 py-2"
						/>
					</label>
					<p class="mt-3 text-sm">{m.chapters_picture()}</p>
					<PictureGrid chosen={picture} onchoose={(p: string) => (picture = p)} />
					<div class="mt-3 flex gap-3">
						<button
							class="bg-brand-primary px-4 py-2 text-white disabled:opacity-50"
							disabled={busy || !name.trim()}
						>
							{m.chapters_save()}
						</button>
						<button type="button" class="px-3 py-2 underline" onclick={() => (start = null)}>
							{m.members_cancel()}
						</button>
					</div>
				</form>
			{/if}
			{#if failed}<p role="alert" class="mt-2 text-red-700">{m.chapters_failed()}</p>{/if}
		{/if}
	</section>
{/if}
