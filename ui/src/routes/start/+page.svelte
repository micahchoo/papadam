<script lang="ts">
	import FirstVisit from '#lib/components/FirstVisit.svelte';
	import { goto } from '$app/navigation';
	import { resolve } from '$app/paths';
	import * as m from '#lib/i18n/messages.js';
</script>

<svelte:head><title>{m.guide_title()}</title></svelte:head>

<div class="px-4 py-8 font-body">
	<h1 class="sr-only">{m.guide_title()}</h1>
	<FirstVisit onend={() => void goto(resolve('groups'))} />
</div>
