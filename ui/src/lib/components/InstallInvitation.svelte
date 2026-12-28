<script lang="ts">
	import * as m from '#lib/i18n/messages.js';
	import { install, invitation, refuseInstall } from '#lib/install.ts';
</script>

{#if $invitation}
	<aside
		class="mx-auto mt-8 max-w-5xl border-2 border-gray-900 bg-white p-4 font-body"
		aria-label={m.install_title()}
	>
		<p class="text-lg font-bold">{m.install_title()}</p>
		<p>{$invitation === 'button' ? m.install_why() : m.install_iphone()}</p>
		<div class="mt-3 flex flex-wrap gap-3">
			{#if $invitation === 'button'}
				<button
					class="bg-brand-primary px-6 py-2.5 text-white hover:opacity-90"
					onclick={() => void install()}
				>
					{m.install_yes()}
				</button>
			{/if}
			<button class="px-4 py-2.5 underline" onclick={refuseInstall}>{m.install_no()}</button>
		</div>
	</aside>
{/if}
