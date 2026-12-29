<script lang="ts">
	import { onMount } from 'svelte';
	import { archive, isAxiosError } from '#lib/api.ts';
	import type { SpokenLine } from '#lib/api.ts';
	import { clock } from '#lib/clock.ts';
	import * as m from '#lib/i18n/messages.js';
	import { playbackPosition, showTranscript } from '#lib/stores.ts';

	const {
		uuid,
		canEdit,
		onseek
	}: { uuid: string; canEdit: boolean; onseek: (seconds: number) => void } = $props();

	/** How long a line lasts when no other comes after it */
	const SPAN = 5;
	/** A short talk needs no search */
	const MANY = 6;

	let lines = $state.raw<SpokenLine[]>([]);
	let word = $state('');
	/** The new line: its time is fixed when the person starts to write */
	let start = $state<number | null>(null);
	let text = $state('');
	let busy = $state(false);
	let error = $state('');
	/** Somebody else changed the line that this person wanted to change */
	let overtaken = $state(false);

	onMount(async () => {
		// Without them the recording is still there to hear
		lines = await archive.words(uuid).then(
			({ data }) => data,
			() => []
		);
	});

	const now = $derived(
		lines.findLastIndex((l) => l.start <= $playbackPosition && $playbackPosition < l.end)
	);
	const wanted = $derived(word.trim().toLocaleLowerCase());
	const shown = $derived(
		wanted ? lines.filter((l) => l.text.toLocaleLowerCase().includes(wanted)) : lines
	);

	async function store(work: () => Promise<{ data: SpokenLine[] }>, failed: string) {
		busy = true;
		error = '';
		overtaken = false;
		try {
			lines = (await work()).data;
			return true;
		} catch (err) {
			overtaken = isAxiosError(err) && err.response?.status === 409;
			if (!overtaken) error = failed;
			return false;
		} finally {
			busy = false;
		}
	}

	const change = (was: SpokenLine | null, line: SpokenLine | null) =>
		store(() => archive.changeLine(uuid, was, line), m.chapters_failed());

	/** What stands at the time of the form: these words go when the form is kept */
	const held = $derived(lines.find((l) => l.start === start) ?? null);

	async function add(e: SubmitEvent): Promise<void> {
		e.preventDefault();
		if (start === null || !text.trim()) return;
		const at = start;
		const next = lines.find((l) => l.start > at);
		const end = Math.min(at + SPAN, next?.start ?? Infinity);
		if (!(await change(held, { start: at, end, text }))) return;
		start = null;
		text = '';
	}

	function begin(): void {
		const at = Math.round($playbackPosition * 10) / 10;
		start = at;
		text = lines.find((l) => l.start === at)?.text ?? '';
	}
</script>

{#if lines.length || canEdit}
	<details
		class="my-4 border-y border-line py-1 font-body"
		open={$showTranscript && lines.length > 0}
	>
		<summary class="cursor-pointer py-2 font-heading text-lg font-bold">{m.words_title()}</summary>
		{#if lines.length > MANY}
			<label class="mb-2 block">
				{m.words_find()}<input
					type="search"
					bind:value={word}
					class="mt-1 w-full border border-gray-400 bg-white px-3 py-2"
				/>
			</label>
			{#if shown.length === 0}<p role="status">{m.words_none()}</p>{/if}
		{/if}
		{#if shown.length}
			<ol class="max-h-80 overflow-y-auto border border-line bg-white">
				{#each shown as line (line)}
					<li class="flex border-b border-line {line === lines[now] ? 'bg-amber-100' : ''}">
						<button
							class="flex min-w-0 grow gap-3 px-2 py-2 text-left hover:bg-gray-100"
							aria-current={line === lines[now] ? 'true' : undefined}
							onclick={() => onseek(line.start)}
						>
							<span class="w-12 shrink-0 text-sm text-gray-600">{clock(line.start)}</span>
							<span class="min-w-0 grow break-words">{line.text}</span>
						</button>
						{#if canEdit}
							<button
								class="h-11 w-11 shrink-0 text-gray-600 hover:text-red-700"
								disabled={busy}
								aria-label={m.words_remove({ text: line.text })}
								onclick={() => void change(line, null)}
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
				<button class="btn mt-3" onclick={begin}>
					{m.words_write({ time: clock($playbackPosition) })}
				</button>
				<p class="mt-1 text-sm text-gray-600">{m.words_note()}</p>
			{:else}
				<form class="mt-3 border border-gray-400 p-3" onsubmit={(e: SubmitEvent) => void add(e)}>
					{#if held}<p class="mb-2 break-words text-gray-700">“{held.text}”</p>{/if}
					<label class="block">
						{m.words_write({ time: clock(start) })}
						<!-- svelte-ignore a11y_autofocus -->
						<textarea
							bind:value={text}
							maxlength="2000"
							required
							autofocus
							rows="2"
							class="btn mt-1 w-full"></textarea>
					</label>
					<div class="mt-2 flex gap-3">
						<button class="btn btn-main" disabled={busy || !text.trim()}>
							{m.chapters_save()}
						</button>
						<button type="button" class="px-3 py-2 underline" onclick={() => (start = null)}>
							{m.members_cancel()}
						</button>
					</div>
				</form>
			{/if}
			<label class="my-3 block text-sm">
				{m.words_file()}{#if lines.length}. {m.words_file_replaces()}{/if}
				<input
					type="file"
					accept=".vtt,.srt,text/vtt"
					disabled={busy}
					class="mt-1 block w-full"
					onchange={(e: Event) => {
						const input = e.currentTarget as HTMLInputElement;
						const file = input.files?.[0];
						if (file) void store(() => archive.setWords(uuid, file), m.words_file_bad());
						input.value = '';
					}}
				/>
			</label>
			{#if overtaken}
				<div role="alert" class="mb-2">
					<p class="text-red-700">{m.words_overtaken()}</p>
					<button
						class="btn mt-1"
						disabled={busy}
						onclick={() => void store(() => archive.words(uuid), m.join_failed())}
					>
						{m.words_newer()}
					</button>
				</div>
			{/if}
			{#if error}<p role="alert" class="mb-2 text-red-700">{error}</p>{/if}
		{/if}
	</details>
{/if}
