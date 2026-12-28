<script lang="ts">
	import * as m from '#lib/i18n/messages.js';
	import { setShared, sharedPhone } from '#lib/shared-phone.ts';
</script>

<section class="mt-10 border-t-2 border-gray-900 pt-5">
	<label class="flex min-h-10 items-center gap-3 font-heading text-xl font-bold">
		<input
			type="checkbox"
			class="h-6 w-6 shrink-0"
			checked={$sharedPhone}
			onchange={(e: Event) => setShared((e.currentTarget as HTMLInputElement).checked)}
		/>
		{m.shared_title()}
	</label>
	<p class="mt-2 text-gray-700">{m.shared_note()}</p>
</section>
