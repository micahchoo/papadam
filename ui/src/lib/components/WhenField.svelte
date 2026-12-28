<script lang="ts">
	import { dateLocale } from '#lib/stores.ts';
	import { monthNames, readWhen, writeWhen } from '#lib/when.ts';
	import * as m from '#lib/i18n/messages.js';

	let { value = $bindable() }: { value: string } = $props();

	let when = $state(readWhen(value));
	const update = (): void => {
		value = writeWhen(when);
	};
</script>

<fieldset class="mb-4">
	<legend class="mb-2 text-sm font-medium text-gray-600">{m.when_label()}</legend>
	<div class="flex flex-wrap gap-2">
		<input
			aria-label={m.when_label()}
			placeholder={m.when_year()}
			bind:value={when.year}
			oninput={update}
			inputmode="numeric"
			maxlength="4"
			pattern="[0-9]{'{4}'}"
			class="w-24 rounded border border-gray-300 px-3 py-2"
		/>
		{#if when.year.trim()}
			<select
				aria-label={m.when_month()}
				bind:value={when.month}
				onchange={update}
				class="rounded border border-gray-300 bg-white px-2 py-2"
			>
				<option value="">{m.when_month()}</option>
				{#each monthNames($dateLocale) as name, i (i)}<option value={String(i + 1)}>
						{name}
					</option>{/each}
			</select>
		{/if}
		{#if when.year.trim() && when.month}
			<select
				aria-label={m.when_day()}
				bind:value={when.day}
				onchange={update}
				class="rounded border border-gray-300 bg-white px-2 py-2"
			>
				<option value="">{m.when_day()}</option>
				{#each { length: 31 } as _, i (i)}<option value={String(i + 1)}>{i + 1}</option>{/each}
			</select>
		{/if}
	</div>
</fieldset>
