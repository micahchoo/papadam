<script lang="ts">
	import { groups } from '#lib/api.ts';
	import NameField from '#lib/components/NameField.svelte';
	import * as m from '#lib/i18n/messages.js';

	let { value = $bindable(), groupId }: { value: string; groupId: number } = $props();
</script>

<NameField bind:value label={m.speaker_label()} most={200} known={() => groups.speakers(groupId)} />
