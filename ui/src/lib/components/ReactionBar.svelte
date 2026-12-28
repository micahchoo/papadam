<script lang="ts">
	import { onMount } from 'svelte';
	import { reactions as api } from '#lib/api.ts';
	import type { Reaction, ReactionKind } from '#lib/api.ts';
	import { isAuthenticated, playbackPosition, selectedMediaDuration } from '#lib/stores.ts';
	import * as m from '#lib/i18n/messages.js';

	const { uuid, onseek }: { uuid: string; onseek: (seconds: number) => void } = $props();

	const SIGNS: Record<ReactionKind, string> = { heart: '♥', question: '?', star: '★' };
	const NAMES: Record<ReactionKind, () => string> = {
		heart: m.touch_heart,
		question: m.touch_question,
		star: m.touch_star
	};
	const KINDS: ReactionKind[] = ['heart', 'question', 'star'];
	/** So few that a thumb can hit one of them */
	const PLACES = 10;

	let all = $state<Reaction[]>([]);
	let failed = $state(false);
	let last = $state<Reaction | null>(null);

	const clock = (s: number): string =>
		`${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, '0')}`;
	const duration = $derived($selectedMediaDuration ?? 0);
	const places = $derived(
		Array.from({ length: PLACES }, (_, i) => {
			const here = all.filter(
				(r) => duration > 0 && Math.min(PLACES - 1, Math.floor((r.at / duration) * PLACES)) === i
			);
			return {
				i,
				here,
				at: Math.min(...here.map((r) => r.at)),
				kinds: KINDS.filter((k) => here.some((r) => r.kind === k))
			};
		})
	);

	onMount(async () => {
		// Without them the recording still plays: no message
		const known = await api.list(uuid).then(
			(r) => r.data,
			() => []
		);
		// The person may have touched already while the list was on its way
		all = [...known.filter((k) => !all.some((r) => r.id === k.id)), ...all];
	});

	async function touch(kind: ReactionKind): Promise<void> {
		failed = false;
		try {
			const { data } = await api.add(uuid, kind, Math.round($playbackPosition * 10) / 10);
			all = [...all.filter((r) => r.id !== data.id), data];
			last = data;
		} catch {
			failed = true;
		}
	}

	async function takeAway(reaction: Reaction): Promise<void> {
		failed = false;
		try {
			await api.remove(reaction.id);
			all = all.filter((r) => r.id !== reaction.id);
			last = null;
		} catch {
			failed = true;
		}
	}

	function go(at: number, here: Reaction[]): void {
		onseek(at);
		last = here.find((r) => r.mine) ?? null;
	}
</script>

{#if all.length || $isAuthenticated}
	<section aria-label={m.touch_label()} class="mb-3 font-body">
		{#if all.length && duration}
			<div class="grid grid-cols-10">
				{#each places as { i, here, at, kinds } (i)}
					{#if here.length}
						<button
							class="min-h-10 border-x border-transparent text-sm leading-tight hover:border-gray-900"
							aria-label={m.touch_go({ time: clock(at), count: here.length })}
							onclick={() => go(at, here)}
						>
							{kinds.map((k) => SIGNS[k]).join('')}{#if here.length > 1}<sub>
									{here.length}
								</sub>{/if}
						</button>
					{:else}<span></span>{/if}
				{/each}
			</div>
		{/if}
		{#if $isAuthenticated}
			<div class="grid grid-cols-3 gap-2">
				{#each KINDS as kind (kind)}
					<button
						class="btn min-w-0 flex-wrap gap-x-2 gap-y-0 px-2 text-lg leading-tight"
						onclick={() => void touch(kind)}
					>
						<span aria-hidden="true">{SIGNS[kind]}</span>
						<span class="min-w-0 break-words text-sm">{NAMES[kind]()}</span>
					</button>
				{/each}
			</div>
		{/if}
		{#if last}
			{const mine = $derived(last)}
			<p role="status" class="mt-1 text-sm">
				{SIGNS[mine.kind]}
				{clock(mine.at)}
				<button class="px-2 py-1 underline" onclick={() => void takeAway(mine)}>
					{m.touch_undo()}
				</button>
			</p>
		{/if}
		{#if failed}<p role="alert" class="mt-1 text-red-700">{m.join_failed()}</p>{/if}
	</section>
{/if}
