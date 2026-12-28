<script lang="ts">
	import { archive } from '#lib/api.ts';
	import type { Chapter, MediaStore } from '#lib/api.ts';
	import { clock } from '#lib/clock.ts';
	import PictureGrid from '#lib/components/PictureGrid.svelte';
	import * as m from '#lib/i18n/messages.js';
	import { playbackPosition } from '#lib/stores.ts';

	/** Touch a person each time they begin. The recording plays on. */
	const {
		recording,
		onchange
	}: { recording: MediaStore; onchange: (recording: MediaStore) => void } = $props();

	// svelte-ignore state_referenced_locally
	let turns = $state.raw<Chapter[]>(recording.turns ?? []);
	let added = $state.raw<[string, string][]>([]);
	let last = $state.raw<{ turn: Chapter; before: Chapter[] } | null>(null);
	let failed = $state(false);
	let name = $state('');
	let picture = $state('');
	let adding = $state(false);

	const people = $derived([
		...new Map([...turns.map((t): [string, string] => [t.name, t.picture]), ...added]).entries()
	]);

	/** People talk fast: each touch counts at once, and the newest list is stored last */
	let storing: Promise<void> = Promise.resolve();
	function store(next: Chapter[]): void {
		turns = next;
		storing = storing.then(async () => {
			if (turns !== next) return;
			try {
				onchange((await archive.setTurns(recording.uuid, next)).data);
				failed = false;
			} catch {
				failed = true;
			}
		});
	}

	function speaks(who: string, face: string): void {
		const start = Math.round($playbackPosition * 10) / 10;
		const turn = { start, name: who, picture: face };
		last = { turn, before: turns };
		store([...turns.filter((t) => t.start !== start), turn].sort((a, b) => a.start - b.start));
	}

	function addPerson(e: SubmitEvent): void {
		e.preventDefault();
		if (!name.trim()) return;
		added = [...added, [name.trim(), picture]];
		name = picture = '';
		adding = false;
	}
</script>

<details class="font-body">
	<summary>{m.turns_title()}</summary>
	<p class="mb-3">{m.turns_how()}</p>
	<div class="flex flex-wrap gap-3">
		{#each people as [who, face] (who)}
			<button class="btn min-h-16 flex-col px-5 py-3 text-lg" onclick={() => speaks(who, face)}>
				{#if face}<span class="text-3xl leading-none" aria-hidden="true">{face}</span>{/if}
				{who}
			</button>
		{/each}
		{#if !adding}
			<button class="btn min-h-16" onclick={() => (adding = true)}>+ {m.turns_person()}</button>
		{/if}
	</div>
	{#if adding}
		<form class="mt-3" onsubmit={addPerson}>
			<label class="block">
				{m.turns_name()}
				<input bind:value={name} maxlength="100" required class="field mt-1 w-full" />
			</label>
			<p class="mt-3">{m.chapters_picture()}</p>
			<PictureGrid chosen={picture} onchoose={(p: string) => (picture = p)} />
			<div class="mt-3 flex gap-3">
				<button class="btn btn-main" disabled={!name.trim()}>{m.turns_person()}</button>
				<button type="button" class="btn" onclick={() => (adding = false)}>
					{m.members_cancel()}
				</button>
			</div>
		</form>
	{/if}
	{#if last}
		<button
			class="mt-3 py-2 underline"
			onclick={() => {
				if (last) store(last.before);
				last = null;
			}}
		>
			{m.turns_undo({ name: last.turn.name, time: clock(last.turn.start) })}
		</button>
	{/if}
	{#if failed}
		<p role="alert" class="mt-3 text-red-700">
			{m.set_not_saved()}
			<button class="underline" onclick={() => store([...turns])}>{m.activity_again()}</button>
		</p>
	{/if}
</details>
