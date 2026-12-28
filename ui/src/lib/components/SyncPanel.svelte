<script lang="ts">
	import { onDestroy } from 'svelte';
	import { isAxiosError, syncs } from '#lib/api.ts';
	import type { SyncState } from '#lib/api.ts';
	import CopyText from '#lib/components/CopyText.svelte';
	import { jobDone } from '#lib/events.ts';
	import * as m from '#lib/i18n/messages.js';
	import { dateLocale } from '#lib/stores.ts';

	const { groupId, onnew }: { groupId: number; onnew: () => unknown } = $props();

	let now = $state<SyncState | null>(null);
	let busy = $state(false);
	let problem = $state('');
	let code = $state('');
	const gone = new AbortController();
	onDestroy(() => gone.abort());

	const WORDS: Record<string, () => string> = {
		bad_code: m.sync_bad_code,
		no_address: m.sync_bad_code,
		no_archive: m.sync_bad_code,
		refused: m.sync_refused,
		unreachable: m.sync_unreachable,
		not_public: m.sync_not_public,
		not_allowed: m.sync_not_allowed
	};
	const said = (word: string): string => (WORDS[word] ?? m.sound_failed)();

	async function run(action: () => Promise<{ data: SyncState }>): Promise<void> {
		busy = true;
		problem = '';
		try {
			now = (await action()).data;
		} catch (error) {
			const answer = isAxiosError(error) ? error.response : undefined;
			problem =
				answer?.status === 400
					? 'bad_code'
					: ((answer?.data as { code?: string } | undefined)?.code ?? 'failed');
		} finally {
			busy = false;
		}
	}

	const connect = (e: SubmitEvent) => {
		e.preventDefault();
		void run(async () => {
			const answer = await syncs.connect(groupId, code);
			code = '';
			return answer;
		});
	};

	const callNow = () =>
		void run(async () => {
			const before = now?.partner?.received;
			await jobDone((await syncs.now(groupId)).data.job_id, gone.signal);
			const after = await syncs.get(groupId);
			if (after.data.partner?.received !== before) onnew();
			return after;
		});

	const when = (at: string): string =>
		new Date(at).toLocaleString($dateLocale, { dateStyle: 'medium', timeStyle: 'short' });
	const button = 'border border-gray-900 px-4 py-2 disabled:opacity-50';
</script>

<details
	class="my-4 font-body"
	ontoggle={(e: Event) => {
		if ((e.currentTarget as HTMLDetailsElement).open && !now) void run(() => syncs.get(groupId));
	}}
>
	<summary class="cursor-pointer">{m.sync_title()}</summary>
	<p class="my-3">{m.sync_note()}</p>
	{#if problem}<p role="alert" class="mb-3 text-red-700">{said(problem)}</p>{/if}
	{#if now?.partner}
		{const p = $derived(now.partner)}
		<p>{m.sync_with({ address: p.address })}</p>
		<p>{m.sync_counts({ received: String(p.received), sent: String(p.sent) })}</p>
		{#if p.worked_at}<p class="text-sm text-gray-700">
				{m.sync_worked({ when: when(p.worked_at) })}
			</p>{/if}
		{#if p.problem && !busy}<p class="mt-2 text-red-700">{said(p.problem)}</p>{/if}
		{#if p.skipped > 0}<p class="mt-2 text-red-700">
				{m.sync_skipped({ count: String(p.skipped) })}
			</p>{/if}
		<div class="mt-3 flex flex-wrap items-center gap-3">
			<button disabled={busy} class={button} onclick={callNow}>
				{busy ? m.sound_working() : m.sync_now()}
			</button>
			<button
				disabled={busy}
				class="px-2 py-2 text-red-700 underline"
				onclick={() => void run(() => syncs.disconnect(groupId))}
			>
				{m.sync_stop()}
			</button>
		</div>
	{:else if now}
		<h3 class="font-bold">{m.sync_give()}</h3>
		{#if now.code}
			<p class="my-2">{m.sync_code_note()}</p>
			<CopyText text={now.code} label={m.sync_code()} />
		{/if}
		{#if now.door}
			{#if !now.code}<p class="mt-2">{m.sync_open()}</p>{/if}
			{#if now.door.used_at}<p class="text-sm text-gray-700">
					{m.sync_used({ when: when(now.door.used_at) })}
				</p>{/if}
			<button
				disabled={busy}
				class="py-2 text-red-700 underline"
				onclick={() => void run(() => syncs.stopCode(groupId))}
			>
				{m.sync_stop()}
			</button>
		{:else}<button
				disabled={busy}
				class="mt-2 {button}"
				onclick={() => void run(() => syncs.makeCode(groupId))}
			>
				{m.sync_make()}
			</button>{/if}
		{#if !now.door}
			<form class="mt-5" onsubmit={connect}>
				<label class="font-bold">
					{m.sync_enter()}<input
						bind:value={code}
						required
						autocomplete="off"
						placeholder="https://…"
						class="mt-1 w-full border border-gray-400 bg-white px-3 py-2 font-normal"
					/>
				</label>
				<button disabled={busy || !code.trim()} class="mt-2 {button}">{m.sync_connect()}</button>
			</form>
		{/if}
	{:else if busy}<p>{m.activity_loading()}</p>{/if}
</details>
