<script lang="ts">
	import type { Part } from '#lib/cut.ts';
	import * as m from '#lib/i18n/messages.js';

	let { player, part = $bindable() }: { player: HTMLMediaElement | null; part: Part } = $props();

	const clock = (s: number): string =>
		`${Math.floor(s / 60)}:${(s % 60).toFixed(1).padStart(4, '0')}`;
	const now = (): number => Math.round((player?.currentTime ?? 0) * 10) / 10;
	const isCut = $derived(part.start !== null || part.end !== null);

	function startHere(): void {
		const start = now();
		part = {
			start: start > 0 ? start : null,
			end: part.end !== null && part.end <= start ? null : part.end
		};
	}

	function endHere(): void {
		const end = now();
		if (end > 0)
			part = { start: part.start !== null && part.start >= end ? null : part.start, end };
	}

	/** It must sound here as it will sound later */
	function listen(): void {
		if (!player) return;
		const el = player;
		const { end } = part;
		el.currentTime = part.start ?? 0;
		void el.play();
		if (end === null) return;
		const stop = (): void => {
			if (el.currentTime < end) return;
			el.pause();
			el.removeEventListener('timeupdate', stop);
		};
		el.addEventListener('timeupdate', stop);
	}
</script>

<fieldset class="mt-3 w-full">
	<legend class="text-sm text-gray-700">{m.trim_how()}</legend>
	<div class="mt-2 flex flex-wrap gap-2">
		<button type="button" class="rounded border border-gray-900 px-3 py-2" onclick={startHere}>
			{m.trim_start()}
		</button>
		<button type="button" class="rounded border border-gray-900 px-3 py-2" onclick={endHere}>
			{m.trim_end()}
		</button>
	</div>
	{#if isCut}
		<p class="mt-2" role="status">
			{m.trim_keeps({
				start: clock(part.start ?? 0),
				end: part.end === null ? m.trim_the_end() : clock(part.end)
			})}
			<button type="button" class="px-2 py-1 underline" onclick={listen}>{m.trim_listen()}</button>
			<button
				type="button"
				class="px-2 py-1 underline"
				onclick={() => (part = { start: null, end: null })}
			>
				{m.trim_undo()}
			</button>
		</p>
	{/if}
</fieldset>
