<script lang="ts">
	import { qrCode } from '#lib/qr.ts';

	const { text, label }: { text: string; label: string } = $props();

	const rows = $derived(qrCode(text));
	/** One path: thousands of squares would be slow on an old phone */
	const path = $derived(
		rows.flatMap((row, y) => row.map((dark, x) => (dark ? `M${x} ${y}h1v1h-1z` : ''))).join('')
	);
</script>

<!-- Black on white with an empty border, in every colour scheme: a scanner needs both -->
<svg
	role="img"
	aria-label={label}
	viewBox="-4 -4 {rows.length + 8} {rows.length + 8}"
	shape-rendering="crispEdges"
	class="w-full max-w-60 bg-white"
>
	<path d={path} fill="#000" />
</svg>
