<script lang="ts">
	import { resolve } from '$app/paths';
	import * as m from '#lib/i18n/messages.js';
	import { page } from '$app/state';
</script>

<div class="flex min-h-[60vh] flex-col items-center justify-center px-4 text-center">
	<h1 class="text-6xl font-bold text-gray-800">{page.status}</h1>

	<p class="mt-4 text-lg text-gray-600">
		{page.status === 404 ? m.error_not_found() : m.error_generic()}
	</p>
	<a href={resolve('')} class="mt-8 rounded bg-brand-primary px-6 py-2 text-white hover:opacity-90">
		{m.error_home()}
	</a>
</div>
