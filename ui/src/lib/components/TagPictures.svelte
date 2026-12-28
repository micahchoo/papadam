<script lang="ts">
	import { resolve } from '$app/paths';
	import type { TagPicture } from '#lib/api.ts';

	const { pictures, groupId }: { pictures: TagPicture[]; groupId: number } = $props();
	const withTag = (tag: string): string =>
		resolve(`search?${new URLSearchParams({ tag, in: String(groupId) }).toString()}`);
</script>

{#if pictures.length}
	<ul class="mt-6 flex flex-wrap gap-3">
		{#each pictures as p (p.id)}
			<li>
				<a
					href={withTag(p.name)}
					class="flex w-24 flex-col items-center border border-gray-300 bg-white px-2 py-3 text-center font-body text-sm hover:border-gray-900"
				>
					<span class="text-4xl leading-tight" aria-hidden="true">{p.picture}</span>
					<span class="mt-1 w-full truncate">{p.name}</span>
				</a>
			</li>
		{/each}
	</ul>
{/if}
