<script lang="ts">
	import { resolve } from '$app/paths';
	import FilesPanel from '#lib/components/FilesPanel.svelte';
	import * as m from '#lib/i18n/messages.js';
	import { currentUser } from '#lib/stores.ts';
</script>

<div class="mx-auto max-w-2xl px-4 py-6">
	<a href={resolve('me')} class="inline-block py-2 font-body underline">← {m.nav_me()}</a>
	{#if $currentUser}<FilesPanel />{:else}
		<p class="mt-4">
			<a href={resolve('auth/login?next=/me/files')} class="btn">{m.nav_login()}</a>
		</p>
	{/if}
</div>
