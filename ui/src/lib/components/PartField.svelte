<script lang="ts">
	import { clockText, moveEnd, secondsIn } from '#lib/note-time.ts';
	import type { TimePart } from '#lib/note-time.ts';
	import * as m from '#lib/i18n/messages.js';
	import { playbackPosition, selectedMediaDuration } from '#lib/stores.ts';

	/** The part of a recording that a note is about: touch, type, or listen until the end of it */
	let { part = $bindable(), onhear }: { part: TimePart; onhear?: (part: TimePart) => void } =
		$props();

	const move = (which: 'start' | 'end', to: number): void => {
		part = moveEnd(part, which, to, $selectedMediaDuration);
	};
	const ends = $derived([
		{ which: 'start' as const, name: m.note_edit_start(), at: part[0] },
		{ which: 'end' as const, name: m.note_edit_end(), at: part[1] }
	]);

	function type(which: 'start' | 'end', field: HTMLInputElement): void {
		const to = secondsIn(field.value);
		if (to !== null) move(which, to);
		// Also after a mistake: the field says what is true
		field.value = clockText(part[which === 'start' ? 0 : 1]);
	}
</script>

<div class="flex flex-wrap items-end gap-x-3 gap-y-3 font-body">
	{#each ends as { which, name, at } (which)}
		<div role="group" aria-label={name}>
			<span class="block text-sm text-gray-600">{name}</span>
			<div class="flex items-center gap-1">
				<button
					type="button"
					class="btn w-10 px-0 text-xl"
					aria-label={m.note_part_earlier({ end: name })}
					onclick={() => move(which, at - 1)}
				>
					−
				</button>
				<input
					value={clockText(at)}
					aria-label={name}
					inputmode="numeric"
					class="field w-14 px-0 text-center tabular-nums"
					onchange={(e: Event) => type(which, e.currentTarget as HTMLInputElement)}
				/>
				<button
					type="button"
					class="btn w-10 px-0 text-xl"
					aria-label={m.note_part_later({ end: name })}
					onclick={() => move(which, at + 1)}
				>
					+
				</button>
			</div>
		</div>
	{/each}
	{#if $playbackPosition > part[0] + 1 && Math.abs($playbackPosition - part[1]) > 1}
		<button type="button" class="btn" onclick={() => move('end', $playbackPosition)}>
			{m.note_part_until({ time: clockText($playbackPosition) })}
		</button>
	{/if}
	{#if onhear}
		<button type="button" class="btn" onclick={() => onhear(part)}>▶ {m.note_part_hear()}</button>
	{/if}
</div>
