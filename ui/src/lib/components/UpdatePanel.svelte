<script lang="ts">
	import { onDestroy } from 'svelte';
	import { stats } from '#lib/api.ts';
	import type { UpdateState } from '#lib/api.ts';
	import * as m from '#lib/i18n/messages.js';

	let now = $state<UpdateState | null>(null);
	let failed = $state(false);
	let away = $state(false);
	let busy = $state(false);
	/** The person saw it run on this page: only then "done" is news */
	let watched = $state(false);
	let timer: ReturnType<typeof setTimeout> | undefined;
	onDestroy(() => clearTimeout(timer));

	const running = $derived(now?.state === 'backup' || now?.state === 'updating');

	const WORDS: Partial<Record<UpdateState['state'], () => string>> = {
		no_source: m.update_no_network,
		no_network: m.update_no_network,
		changed_here: m.update_changed_here,
		backup_failed: m.update_backup_failed,
		went_back: m.update_went_back,
		failed: m.update_failed
	};

	async function load(): Promise<void> {
		clearTimeout(timer);
		try {
			now = (await stats.update()).data;
			failed = away = false;
		} catch {
			// While the new version starts, nobody answers
			if (running) away = true;
			else failed = true;
		}
		if (running) watched = true;
		if (running || now?.wish) timer = setTimeout(() => void load(), 4000);
	}
	void load();

	async function wish(what: 'look' | 'update'): Promise<void> {
		busy = true;
		try {
			await stats.wishUpdate(what);
			watched = what === 'update';
		} catch {
			// The next answer says why
		} finally {
			busy = false;
		}
		await load();
	}
</script>

<section class="mb-8 font-body">
	<h2 class="font-heading text-2xl font-bold">{m.update_title()}</h2>
	{#if failed}
		<p role="alert" class="mt-3 text-red-700">
			{m.health_failed()}
			<button class="underline" onclick={() => void load()}>{m.activity_again()}</button>
		</p>
	{:else if !now}<p class="mt-3 text-gray-600">{m.activity_loading()}</p>
	{:else if !now.ready && !running}
		<p class="mt-3">{m.update_not_ready()}</p>
		<code class="mt-1 block overflow-x-auto border border-gray-300 bg-white p-3">
			./scripts/update.sh --button
		</code>
	{:else}
		{#if now.version}<p class="mt-2 text-sm text-gray-700">
				{m.update_now_running({ version: now.version })}
			</p>{/if}
		<div role="status">
			{#if away}<p class="mt-3 font-bold">{m.update_away()}</p>
			{:else if now.state === 'backup'}<p class="mt-3 font-bold">{m.update_backup()}</p>
			{:else if now.state === 'updating'}<p class="mt-3 font-bold">{m.update_updating()}</p>
			{:else if now.wish}<p class="mt-3 font-bold">{m.update_wish()}</p>
			{:else if now.state === 'done' && watched}
				<p class="mt-3 font-bold">{m.update_done()}</p>
				<button
					class="mt-2 bg-brand-primary px-5 py-3 text-white"
					onclick={() => location.reload()}
				>
					{m.update_reload()}
				</button>
			{:else if WORDS[now.state]}<p class="mt-3 text-red-700">{WORDS[now.state]?.()}</p>{/if}
		</div>
		{#if !running && !now.wish}
			{#if now.count > 0}
				<h3 class="mt-3 font-bold">{m.update_new()}</h3>
				<ul class="ml-5 list-disc">
					{#each now.news as line, i (i)}<li>{line}</li>{:else}<li>{m.update_small()}</li>{/each}
				</ul>
				<p class="mt-3 text-sm text-gray-700">{m.update_note()}</p>
				<button
					disabled={busy}
					class="mt-2 bg-brand-primary px-5 py-3 text-white disabled:opacity-50"
					onclick={() => void wish('update')}
				>
					{m.update_do()}
				</button>
			{:else}
				<p class="mt-3">{m.update_nothing()}</p>
				<button
					disabled={busy}
					class="mt-2 border border-gray-900 px-4 py-2 disabled:opacity-50"
					onclick={() => void wish('look')}
				>
					{m.update_look()}
				</button>
			{/if}
		{/if}
	{/if}
</section>
