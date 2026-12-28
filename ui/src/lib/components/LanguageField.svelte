<script lang="ts">
	import { languages } from '#lib/api.ts';
	import NameField from '#lib/components/NameField.svelte';
	import * as m from '#lib/i18n/messages.js';

	let { value = $bindable(), groupId }: { value: string; groupId: number } = $props();
</script>

<NameField bind:value label={m.spoken_language()} most={80} known={() => languages(groupId)} />
