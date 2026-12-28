<script lang="ts">
	import * as m from '#lib/i18n/messages.js';
	import { onMount } from 'svelte';
	import { resolve } from '$app/paths';
	import { forgetPerson, sharedPhone } from '#lib/shared-phone.ts';

	onMount(async () => {
		await forgetPerson();
		// A new page, and no step back: the lists of this person are also in the memory
		window.location.replace($sharedPhone ? resolve('auth/login') : resolve(''));
	});
</script>

<div class="flex min-h-[70vh] items-center justify-center">
	<p class="text-gray-500">{m.logout_busy()}</p>
</div>
