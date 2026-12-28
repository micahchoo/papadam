<script lang="ts">
	import { resolve } from '$app/paths';
	import { closeGuide, guideSeen } from '#lib/guide.ts';
	import * as m from '#lib/i18n/messages.js';
</script>

{#if !$guideSeen}
	<aside
		class="mx-auto mb-6 flex max-w-5xl flex-wrap items-center gap-3 border-2 border-gray-900 bg-white p-4 font-body"
	>
		<p class="flex-1 basis-60 text-lg"><span aria-hidden="true">👋</span>{m.guide_new()}</p>

		<a href={resolve('start')} class="bg-brand-primary px-6 py-3 text-white">
			{m.guide_start()}
		</a>

		<button class="px-3 py-3 underline" onclick={closeGuide}>{m.guide_not_now()}</button>
	</aside>
{/if}
