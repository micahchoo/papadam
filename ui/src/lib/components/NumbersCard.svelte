<script lang="ts">
	import * as m from '#lib/i18n/messages.js';
	import type { ArchiveNumbers } from '#lib/numbers.ts';
	import { dateLocale } from '#lib/stores.ts';

	const { numbers }: { numbers: ArchiveNumbers } = $props();

	const PARTS: Record<string, () => string> = {
		storage: m.health_storage,
		worker: m.health_worker,
		conversions: m.health_conversions,
		disk: m.health_disk,
		files: m.health_files,
		backup: m.health_backup
	};
	const count = (n: number): string => n.toLocaleString($dateLocale);
	const parts = $derived(numbers.bad.map((name) => PARTS[name]?.() ?? name).join(', '));
</script>

{#if numbers.bad.length > 0}
	<p class="font-semibold text-red-700">⚠ {m.nums_needs_help({ parts })}</p>
{:else}
	<p class="text-green-800">✓ {m.nums_works()}</p>
{/if}
<dl class="mt-3 grid grid-cols-3 gap-3">
	{#each [[m.nums_recordings(), numbers.recordings], [m.nums_new(), numbers.new_recordings], [m.nums_people(), numbers.people]] as const as [name, number] (name)}
		<div class="flex flex-col-reverse justify-end">
			<dt class="text-sm text-gray-600">{name}</dt>
			<dd class="text-2xl font-bold">{count(number)}</dd>
		</div>
	{/each}
</dl>
<p class="mt-3 text-gray-700">
	{numbers.newest === null
		? m.nums_none_yet()
		: m.nums_newest({
				date: new Date(numbers.newest).toLocaleDateString($dateLocale, {
					dateStyle: 'long',
					timeZone: 'UTC'
				})
			})}
</p>
