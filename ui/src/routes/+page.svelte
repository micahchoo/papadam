<script lang="ts">
	import * as m from '#lib/i18n/messages.js';
	import { asset, resolve } from '$app/paths';
	import { guideSeen } from '#lib/guide.ts';
	import { uiConfig } from '#lib/stores.ts';
</script>

<section
	id="cover"
	class="flex min-h-[90vh] w-full bg-[var(--scheme-bg,#f3f4f6)] p-4 pt-10 md:items-center md:justify-center md:p-1"
>
	<div
		class="flex flex-col items-center justify-center gap-x-10 rounded-lg p-2 pt-10 lg:flex-row lg:p-10"
	>
		<!-- Image Section -->
		<div class="flex-shrink-0">
			<img
				class="h-40 md:h-52"
				src={$uiConfig?.brand_logo_url || asset('img/Frame 4.png')}
				alt={$uiConfig?.brand_name ?? 'Logo'}
			/>
		</div>
		<!-- Text Section -->
		<div class="min-w-0 max-w-full text-center lg:text-left">
			<h1 class="my-5 break-words text-4xl font-black text-white md:text-6xl">
				{$uiConfig?.brand_name ?? 'Papad.alt'}
			</h1>
			<p class="mt-1 max-w-md text-sm text-gray-100 md:text-lg">
				{m.home_about()}
			</p>
			<a
				href={resolve('groups')}
				class="mt-5 block w-full rounded bg-white px-4 py-2 text-center text-brand-primary hover:bg-brand-primary hover:text-white"
			>
				{m.home_collections()}
			</a>
			{#if !$guideSeen}
				<a
					href={resolve('start')}
					class="mt-3 block w-full rounded border-2 border-white px-4 py-2 text-center text-white"
				>
					{m.guide_new()}
				</a>
			{/if}
		</div>
	</div>
</section>

<style>
	#cover {
		background-image: url('/img/cover.jpg');
		background-size: cover;
		background-repeat: no-repeat;
		background-color: rgba(0, 0, 0, 0.7); /* 70% black overlay */
		background-blend-mode: darken; /* Blend the color with the image */
	}
</style>
