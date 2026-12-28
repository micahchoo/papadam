<script lang="ts">
	import { onDestroy } from 'svelte';
	import { allRecordings } from '#lib/keep.ts';
	import { markOf, nameOf } from '#lib/many-files.ts';
	import * as m from '#lib/i18n/messages.js';
	import { WaitsInOutbox } from '#lib/outbox.ts';
	import { sendRecording } from '#lib/send-recording.ts';
	import { groupMediaList } from '#lib/stores.ts';

	interface Props {
		files: File[];
		groupId: number;
		/** A new form with what all of them have in common */
		form: () => FormData;
		onclose: () => void;
	}
	const { files, groupId, form, onclose }: Props = $props();

	type State = 'waiting' | 'sending' | 'offline' | 'wifi' | 'here' | 'already' | 'kept' | 'failed';
	interface Row {
		name: string;
		state: State;
		share: number;
	}
	// svelte-ignore state_referenced_locally
	const rows = $state<Row[]>(
		files.map((file) => ({ name: nameOf(file), state: 'waiting', share: 0 }))
	);
	const stopper = new AbortController();
	let running = $state(false);

	const done = $derived(rows.filter((r) => r.state === 'here' || r.state === 'already').length);
	const failed = $derived(rows.some((r) => r.state === 'failed'));

	const WORDS: Record<State, () => string> = {
		waiting: m.upload_waiting,
		sending: m.upload_sending,
		offline: m.upload_waiting_network,
		wifi: m.outbox_wifi,
		here: m.many_here,
		already: m.many_already,
		kept: m.many_kept,
		failed: m.many_failed
	};

	async function known(): Promise<Set<string>> {
		try {
			return new Set((await allRecordings(groupId)).map((r) => markOf(r.orig_name, r.orig_size)));
		} catch {
			// Without a network nobody knows. Then a double is better than a loss.
			return new Set();
		}
	}

	// One after the other: a weak network and a small server get no more at once
	async function send(): Promise<void> {
		running = true;
		const here = await known();
		for (const [i, file] of files.entries()) {
			const row = rows[i];
			if (stopper.signal.aborted) return;
			if (!row || (row.state !== 'waiting' && row.state !== 'failed')) continue;
			if (here.has(markOf(file.name, file.size))) {
				row.state = 'already';
				continue;
			}
			row.state = 'sending';
			const data = form();
			data.append('name', row.name);
			try {
				const made = await sendRecording(file, data, stopper.signal, (p) => {
					row.share = p.share;
					row.state = p.wifi ? 'wifi' : p.waiting ? 'offline' : 'sending';
				});
				row.state = 'here';
				groupMediaList.update((list) => [...list, made]);
			} catch (err) {
				if (stopper.signal.aborted) return;
				row.state = err instanceof WaitsInOutbox ? 'kept' : 'failed';
			}
		}
		running = false;
	}
	void send();
	onDestroy(() => stopper.abort());
</script>

<svelte:window
	onbeforeunload={(e: BeforeUnloadEvent) => {
		if (running) e.preventDefault();
	}}
/>

<div class="font-body">
	<p role="status" class="text-lg font-bold">
		{m.many_progress({ done: String(done), count: String(rows.length) })}
	</p>
	<progress max={rows.length} value={done} aria-label={m.upload_sending()} class="mt-2 h-3 w-full"
	></progress>
	<ul class="mt-4 max-h-[50vh] divide-y divide-gray-200 overflow-y-auto border-y border-gray-300">
		{#each rows as row}
			<li class="flex items-baseline justify-between gap-4 py-2">
				<span class="min-w-0 break-words">{row.name}</span>
				<span
					class="max-w-[50%] shrink-0 text-right text-sm {row.state === 'failed'
						? 'font-bold text-red-700'
						: row.state === 'here'
							? 'text-green-700'
							: 'text-gray-600'}"
				>
					{row.state === 'here' || row.state === 'already' ? '✓ ' : ''}{row.state === 'sending' &&
					row.share
						? m.upload_share({ percent: String(Math.floor(row.share * 100)) })
						: WORDS[row.state]()}
				</span>
			</li>
		{/each}
	</ul>
	{#if running}<p class="mt-3 text-sm text-gray-700">{m.many_stop_note()}</p>{/if}
	<div class="mt-4 flex flex-wrap gap-3">
		<button class="border border-gray-900 px-6 py-3" onclick={onclose}>
			{running ? m.upload_stop() : m.many_close()}
		</button>
		{#if !running && failed}<button
				class="bg-brand-primary px-6 py-3 text-white"
				onclick={() => void send()}
			>
				{m.activity_again()}
			</button>{/if}
	</div>
</div>
