<script lang="ts">
	import type { Annotation } from '#lib/api.ts';
	import * as m from '#lib/i18n/messages.js';
	import { plainWords } from '#lib/plain-words.ts';
	import { showsAt, spotBetween, spotOf } from '#lib/spot.ts';
	import type { Spot } from '#lib/spot.ts';
	import { playbackPosition } from '#lib/stores.ts';

	interface Props {
		notes: Annotation[];
		/** The person is about to touch the picture */
		pointing: boolean;
		drawn: Spot | null;
		/** The uuid of the note that is open */
		chosen: string;
	}
	let { notes, pointing, drawn = $bindable(), chosen = $bindable() }: Props = $props();

	const spots = $derived(
		notes.flatMap((note) => {
			const spot = spotOf(note.media_target);
			return spot && (note.uuid === chosen || showsAt(note.media_target, $playbackPosition))
				? [{ note, spot }]
				: [];
		})
	);

	let from: { x: number; y: number } | null = null;
	/** For the arrow keys */
	let cursor = $state({ x: 50, y: 50 });

	function place(e: PointerEvent): { x: number; y: number; shape: number } {
		const box = (e.currentTarget as HTMLElement).getBoundingClientRect();
		return {
			x: ((e.clientX - box.left) / box.width) * 100,
			y: ((e.clientY - box.top) / box.height) * 100,
			shape: box.width / box.height
		};
	}

	function down(e: PointerEvent): void {
		(e.currentTarget as HTMLElement).setPointerCapture(e.pointerId);
		from = place(e);
		drawn = null;
	}
	function move(e: PointerEvent): void {
		if (!from) return;
		const to = place(e);
		drawn = spotBetween(from, to, to.shape);
	}
	function up(e: PointerEvent): void {
		move(e);
		from = null;
	}

	const STEPS: Record<string, [number, number]> = {
		ArrowLeft: [-4, 0],
		ArrowRight: [4, 0],
		ArrowUp: [0, -4],
		ArrowDown: [0, 4]
	};
	function key(e: KeyboardEvent): void {
		const step = STEPS[e.key];
		if (!step && e.key !== 'Enter') return;
		e.preventDefault();
		if (step)
			cursor = {
				x: Math.min(100, Math.max(0, cursor.x + step[0])),
				y: Math.min(100, Math.max(0, cursor.y + step[1]))
			};
		const box = (e.currentTarget as HTMLElement).getBoundingClientRect();
		drawn = spotBetween(cursor, cursor, box.width / box.height || 1);
	}

	const at = (s: Spot): string => `left:${s.x}%;top:${s.y}%;width:${s.w}%;height:${s.h}%`;
	const words = (note: Annotation): string =>
		plainWords(note.annotation_text) || (note.names_person ? m.spot_spoken() : m.spot_show());
</script>

<!-- A dark and a light line together show on every picture -->
{#each spots as { note, spot } (note.uuid)}
	<button
		type="button"
		class="spot absolute {note.uuid === chosen ? 'chosen' : ''}"
		style={at(spot)}
		aria-label={words(note)}
		aria-pressed={note.uuid === chosen}
		disabled={pointing}
		onclick={() => (chosen = note.uuid === chosen ? '' : note.uuid)}
	></button>
{/each}
{#if pointing}
	<button
		type="button"
		class="absolute inset-0 cursor-crosshair touch-none"
		aria-label={m.spot_area()}
		onpointerdown={down}
		onpointermove={move}
		onpointerup={up}
		onpointercancel={() => (from = null)}
		onkeydown={key}
	></button>
{/if}
{#if drawn}<div class="spot chosen pointer-events-none absolute" style={at(drawn)}></div>{/if}

<style>
	.spot {
		border-radius: 50%;
		border: 3px solid white;
		box-shadow:
			0 0 0 2px black,
			inset 0 0 0 2px black;
	}
	.chosen {
		border-color: #facc15;
		border-width: 4px;
	}
</style>
