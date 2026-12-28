<script lang="ts">
	import { languages } from '#lib/api.ts';
	import NameField from '#lib/components/NameField.svelte';
	import * as m from '#lib/i18n/messages.js';

	let {
		value = $bindable(),
		groupId,
		label = m.spoken_language()
	}: { value: string; groupId: number; label?: string } = $props();
</script>

<NameField bind:value {label} most={80} known={() => languages(groupId)} />
