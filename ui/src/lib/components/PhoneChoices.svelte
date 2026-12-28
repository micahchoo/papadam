<script lang="ts">
	import { onMount } from 'svelte';
	import { knowsWifi, onlyOnWifi, setOnlyOnWifi } from '#lib/outbox.ts';
	import { large, lowData } from '#lib/this-phone.ts';
	import * as m from '#lib/i18n/messages.js';

	let wifi = $state(false);
	const knows = knowsWifi();
	const lowByPhone = lowData.byPhone;
	onMount(async () => {
		wifi = await onlyOnWifi();
	});

	const on = (e: Event): boolean => (e.currentTarget as HTMLInputElement).checked;
</script>

{#snippet choice(
	title: string,
	note: string,
	checked: boolean,
	change: (on: boolean) => void,
	cannot = false,
	why = ''
)}
	<div class="border-b border-line py-4">
		<label class="flex min-h-11 items-center gap-3 text-lg font-bold">
			<input
				type="checkbox"
				class="h-7 w-7 shrink-0"
				{checked}
				disabled={cannot}
				onchange={(e: Event) => change(on(e))}
			/>
			{title}
		</label>
		<p class="mt-1 text-gray-700">{note}</p>
		{#if why}<p class="mt-1 text-gray-700">{why}</p>{/if}
	</div>
{/snippet}

{@render choice(m.phone_large(), m.phone_large_note(), $large, large.set)}
{@render choice(
	m.phone_low(),
	m.phone_low_note(),
	$lowData,
	lowData.set,
	false,
	$lowByPhone ? m.phone_low_by_phone() : ''
)}
{@render choice(
	m.phone_wifi(),
	knows ? m.phone_wifi_note() : m.phone_wifi_cannot(),
	wifi,
	(next) => {
		wifi = next;
		void setOnlyOnWifi(next);
	},
	!knows && !wifi
)}
