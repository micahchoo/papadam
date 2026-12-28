<script lang="ts">
	import * as m from '#lib/i18n/messages.js';
	import { install, invitation, refuseInstall } from '#lib/install.ts';
</script>

{#if $invitation}
	<aside
		class="mx-auto mt-8 max-w-5xl rounded-card border border-line bg-white p-4 font-body"
		aria-label={m.install_title()}
	>
		<p class="text-lg font-bold">{m.install_title()}</p>
		<p>{$invitation === 'button' ? m.install_why() : m.install_iphone()}</p>
		<div class="mt-3 flex flex-wrap gap-3">
			{#if $invitation === 'button'}
				<button class="btn btn-main" onclick={() => void install()}>
					{m.install_yes()}
				</button>
			{/if}
			<button class="px-4 py-2.5 underline" onclick={refuseInstall}>{m.install_no()}</button>
		</div>
	</aside>
{/if}
