<script lang="ts">
	import * as m from '$lib/i18n/messages';
	import { onMount } from 'svelte';
	import { goto } from '$app/navigation';
	import { clearSession } from '$lib/api';
	import { currentUser } from '$lib/stores';

	onMount(async () => {
		await clearSession();
		currentUser.set(null);
		await goto('/');
	});
</script>

<div class="flex min-h-[70vh] items-center justify-center">
	<p class="text-gray-500">{m.logout_busy()}</p>
</div>
