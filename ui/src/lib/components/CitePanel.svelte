<script lang="ts">
	import { resolve } from '$app/paths';
	import type { MediaStore } from '#lib/api.ts';
	import { bibtex, citeLine } from '#lib/cite.ts';
	import CopyText from '#lib/components/CopyText.svelte';
	import * as m from '#lib/i18n/messages.js';
	import { dateLocale, uiConfig } from '#lib/stores.ts';

	const { recording }: { recording: MediaStore } = $props();

	const cited = $derived({
		...recording,
		collection: recording.group.name,
		site: $uiConfig?.brand_name ?? 'papadam',
		address: `${window.location.origin}${resolve('')}groups/${recording.group.id}/media/${recording.uuid}`
	});
	const today = new Date();
	const day = $derived(today.toLocaleDateString($dateLocale, { dateStyle: 'long' }));
	const isoDay = [
		today.getFullYear(),
		String(today.getMonth() + 1).padStart(2, '0'),
		String(today.getDate()).padStart(2, '0')
	].join('-');
</script>

<details class="font-body">
	<summary>{m.cite_title()}</summary>
	<p class="mb-3">{m.cite_note()}</p>
	<p class="mb-1">{m.cite_line()}</p>
	<CopyText text={citeLine(cited, m.cite_seen({ day }))} label={m.cite_line()} />
	<p class="mb-1 mt-4">{m.cite_program()}</p>
	<CopyText text={bibtex(cited, isoDay)} label={m.cite_program()} />
</details>
