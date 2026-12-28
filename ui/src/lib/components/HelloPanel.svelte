<script lang="ts">
	import { onMount } from 'svelte';
	import { me } from '#lib/api.ts';
	import * as m from '#lib/i18n/messages.js';
	import VoiceField from './VoiceField.svelte';

	let url = $state<string | null>(null);
	onMount(async () => {
		url = await me.hello().then(
			({ data }) => data.url,
			() => null
		);
	});
</script>

<section class="mt-10 border-t-2 border-gray-900 pt-5">
	<h2 class="mb-2 font-heading text-2xl font-bold">{m.hello_title()}</h2>
	<p class="mb-4 text-gray-700">{m.hello_note()}</p>
	<VoiceField
		label={m.hello_title()}
		{url}
		removeLabel={m.hello_remove()}
		save={async (file: File) => (await me.setHello(file)).data.url}
		remove={async () => {
			await me.removeHello();
			return '';
		}}
		onchange={(next: string) => (url = next)}
	/>
</section>
