<script lang="ts">
	import { resolve } from '$app/paths';
	import { onMount } from 'svelte';
	import { archive } from '#lib/api.ts';
	import type { MediaStore } from '#lib/api.ts';
	import * as m from '#lib/i18n/messages.js';

	interface Props {
		/** UUID of the media this annotation points at (Annotation.media_ref_uuid). */
		uuid: string;
	}

	const { uuid }: Props = $props();

	let media = $state<MediaStore | null>(null);
	let loading = $state(true);
	let failed = $state(false);

	onMount(async () => {
		try {
			const { data } = await archive.get(uuid);
			media = data;
		} catch {
			failed = true;
		} finally {
			loading = false;
		}
	});
</script>

{#if loading}
	<p class="mt-2 font-body text-sm text-gray-400">{m.media_ref_loading()}</p>
{:else if failed || media === null}
	<p class="mt-2 font-body text-sm text-gray-500">
		{m.media_ref_unavailable()} <code class="font-mono text-xs">{uuid}</code>
	</p>
{:else}
	<a
		href={resolve(`groups/${media.group.id}/media/${media.uuid}`)}
		class="mt-2 flex items-center gap-3 border border-gray-200 bg-gray-50 p-3 transition-colors hover:border-brand-primary hover:bg-white"
	>
		<span
			class="bg-brand-primary/10 flex h-10 w-10 flex-shrink-0 items-center justify-center text-brand-primary"
			aria-hidden="true"
		>
			<svg
				xmlns="http://www.w3.org/2000/svg"
				viewBox="0 0 24 24"
				fill="none"
				stroke="currentColor"
				stroke-width="2"
				class="h-5 w-5"
			>
				<path d="M9 18V5l12-2v13" />
				<circle cx="6" cy="18" r="3" />
				<circle cx="18" cy="16" r="3" />
			</svg>
		</span>
		<span class="min-w-0 flex-1">
			<span class="block font-body text-xs uppercase tracking-wide text-gray-400">
				{m.media_ref_label()}
			</span>
			<span class="block truncate font-heading text-sm font-bold text-gray-900">{media.name}</span>
			<span class="block truncate font-body text-xs text-gray-500">{media.group.name}</span>
		</span>
	</a>
{/if}
