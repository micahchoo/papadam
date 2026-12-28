<script lang="ts">
	// Only for a test: the picture and the panel together, as on the page of a recording
	import type { Annotation } from '#lib/api.ts';
	import type { Spot } from '#lib/spot.ts';
	import SpotLayer from './SpotLayer.svelte';
	import SpotPanel from './SpotPanel.svelte';

	const {
		notes,
		mayAdd,
		timed,
		onpoint,
		onadd
	}: {
		notes: Annotation[];
		mayAdd: boolean;
		timed: boolean;
		onpoint: () => void;
		onadd: (n: Annotation) => void;
	} = $props();
	let pointing = $state(false);
	let drawn = $state<Spot | null>(null);
	let chosen = $state('');
</script>

<SpotLayer {notes} {pointing} bind:drawn bind:chosen />
<section>
	<SpotPanel
		recordingUuid="r"
		{notes}
		{mayAdd}
		{timed}
		bind:pointing
		bind:drawn
		bind:chosen
		{onpoint}
		{onadd}
	/>
</section>
