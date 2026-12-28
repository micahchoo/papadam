<script lang="ts">
	import type { TimePart } from '#lib/note-time.ts';
	import * as m from '#lib/i18n/messages.js';

	interface Props {
		/** How loud each part is, 0 to 100 */
		shape: number[];
		duration: number;
		position: number;
		/** Where the notes are, in seconds */
		parts: [number, number][];
		onseek: (seconds: number) => void;
		/** The part that is marked now, and what to do with a new one */
		marked?: TimePart | null;
		onmark?: (part: TimePart) => void;
	}
	const { shape, duration, position, parts, onseek, marked = null, onmark }: Props = $props();

	const STEP = 5;
	const HEIGHT = 48;

	const clock = (s: number): string =>
		`${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, '0')}`;
	const go = (seconds: number): void => {
		if (duration > 0) onseek(Math.max(0, Math.min(duration, seconds)));
	};
	/** Seconds as a place in the drawing, which is as wide as it has bars */
	const x = (seconds: number): number =>
		duration > 0 ? (Math.min(seconds, duration) / duration) * shape.length : 0;

	function secondsAt(e: MouseEvent & { currentTarget: HTMLElement }): number {
		const { left, width } = e.currentTarget.getBoundingClientRect();
		return Math.max(0, Math.min(1, (e.clientX - left) / width)) * duration;
	}
	function touch(e: MouseEvent & { currentTarget: HTMLElement }): void {
		// The end of a drawing is also a click
		if (drew) drew = false;
		else go(secondsAt(e));
	}

	/** A finger is never still: less than this is a touch, not a drawing */
	const STILL = 12;
	let from = $state.raw<{ x: number; at: number } | null>(null);
	let drawn = $state.raw<TimePart | null>(null);
	let drew = false;

	function press(e: PointerEvent & { currentTarget: HTMLElement }): void {
		drew = false;
		if (!onmark || duration <= 0 || e.button !== 0) return;
		from = { x: e.clientX, at: secondsAt(e) };
		e.currentTarget.setPointerCapture?.(e.pointerId);
	}
	function draw(e: PointerEvent & { currentTarget: HTMLElement }): void {
		if (!from || (!drawn && Math.abs(e.clientX - from.x) < STILL)) return;
		const to = secondsAt(e);
		drawn = [Math.min(from.at, to), Math.max(from.at, to)];
	}
	function letGo(): void {
		if (drawn) {
			drew = true;
			onmark?.(drawn);
		}
		from = drawn = null;
	}
	const shown = $derived(drawn ?? marked);

	function key(e: KeyboardEvent): void {
		const to = { ArrowRight: position + STEP, ArrowLeft: position - STEP, Home: 0, End: duration }[
			e.key
		];
		if (to === undefined) return;
		e.preventDefault();
		go(to);
	}
</script>

<div
	role="slider"
	tabindex="0"
	aria-label={m.shape_label()}
	aria-valuemin={0}
	aria-valuemax={Math.round(duration)}
	aria-valuenow={Math.round(position)}
	aria-valuetext="{clock(position)} / {clock(duration)}"
	class="mt-2 cursor-pointer touch-pan-y select-none focus:outline-none focus-visible:ring"
	onclick={touch}
	onpointerdown={press}
	onpointermove={draw}
	onpointerup={letGo}
	onpointercancel={() => (from = drawn = null)}
	onkeydown={key}
>
	<svg
		viewBox="0 0 {shape.length} {HEIGHT + 6}"
		preserveAspectRatio="none"
		class="block h-16 w-full"
		aria-hidden="true"
	>
		{#if shown}
			<rect
				x={x(shown[0])}
				y="0"
				width={Math.max(0.5, x(shown[1]) - x(shown[0]))}
				height={HEIGHT}
				class="fill-brand-accent"
				opacity="0.35"
			/>
		{/if}
		{#each shape as loud, i (i)}
			{const tall = $derived(Math.max(1, (loud / 100) * HEIGHT))}
			<rect
				x={i + 0.15}
				y={(HEIGHT - tall) / 2}
				width="0.7"
				height={tall}
				class={i < x(position) ? 'fill-brand-primary' : 'fill-gray-400'}
			/>
		{/each}
		{#each parts as [start, end], i (i)}
			<rect
				x={x(start)}
				y={HEIGHT + 1}
				width={Math.max(1, x(end) - x(start))}
				height="4"
				class="fill-gray-900"
				opacity="0.6"
			/>
		{/each}
	</svg>
</div>
{#if onmark !== undefined || parts.length}<p class="font-body text-sm text-gray-600">
		{onmark ? m.shape_mark() : m.shape_notes()}
	</p>{/if}
