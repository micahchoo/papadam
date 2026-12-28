<script lang="ts">
	import PhoneChoices from '#lib/components/PhoneChoices.svelte';
	import PhoneTest from '#lib/components/PhoneTest.svelte';
	import { resolve } from '$app/paths';
	import * as m from '#lib/i18n/messages.js';
</script>

<svelte:head><title>{m.phone_title()}</title></svelte:head>

<div class="mx-auto max-w-xl px-4 py-8 font-body">
	<h1 class="font-heading text-3xl font-bold">{m.phone_title()}</h1>
	<PhoneChoices />
	<PhoneTest />
	<p class="mt-6"><a class="underline" href={resolve('settings/words')}>{m.own_title()}</a></p>
	<p class="mt-10 border-t border-line pt-5">
		<a class="underline" href={resolve('start')}>{m.guide_new()}</a>
	</p>
</div>
