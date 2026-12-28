<script lang="ts">
	import * as m from '#lib/i18n/messages.js';

	interface Props {
		/** How loud each part is, 0 to 100 */
		shape: number[];
		duration: number;
		position: number;
		/** Where the notes are, in seconds */
		parts: [number, number][];
		onseek: (seconds: number) => void;
	}
	const { shape, duration, position, parts, onseek }: Props = $props();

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

	function touch(e: MouseEvent & { currentTarget: HTMLElement }): void {
		const { left, width } = e.currentTarget.getBoundingClientRect();
		go(((e.clientX - left) / width) * duration);
	}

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
	class="mt-2 cursor-pointer focus:outline-none focus-visible:ring"
	onclick={touch}
	onkeydown={key}
>
	<svg
		viewBox="0 0 {shape.length} {HEIGHT + 6}"
		preserveAspectRatio="none"
		class="block h-16 w-full"
		aria-hidden="true"
	>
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
{#if parts.length}<p class="font-body text-xs text-gray-600">{m.shape_notes()}</p>{/if}
