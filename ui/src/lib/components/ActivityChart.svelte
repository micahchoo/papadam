<script lang="ts">
	import { columns } from '#lib/activity.ts';
	import type { Column } from '#lib/activity.ts';
	import type { DailyStat } from '#lib/api.ts';
	import { dateLocale } from '#lib/stores.ts';
	import * as m from '#lib/i18n/messages.js';

	const { label, rows }: { label: string; rows: DailyStat[] } = $props();

	const chart = $derived(columns(rows));
	const total = $derived(rows.reduce((n, r) => n + r.total, 0));
	const top = $derived(Math.max(1, ...chart.columns.map((c) => c.total)));
	const last = $derived(chart.columns.length - 1);
	let picked = $state<number | null>(null);
	const shown = $derived(picked === null ? undefined : chart.columns[picked]);

	const per = $derived(
		{
			day: m.activity_per_day,
			week: m.activity_per_week,
			month: m.activity_per_month,
			year: m.activity_per_year
		}[chart.unit]()
	);

	function name(c: Column | undefined): string {
		if (!c) return '';
		const parts: Intl.DateTimeFormatOptions =
			chart.unit === 'year'
				? { year: 'numeric' }
				: chart.unit === 'month'
					? { month: 'short', year: 'numeric' }
					: { day: 'numeric', month: 'short', year: 'numeric' };
		const date = c.start.toLocaleDateString($dateLocale, { ...parts, timeZone: 'UTC' });
		return chart.unit === 'week' ? m.activity_week_of({ date }) : date;
	}

	const readout = (c: Column | undefined): string =>
		c ? `${c.total.toLocaleString($dateLocale)}, ${name(c)}` : '';

	/** The nearest column, so that thin columns and gaps are easy to hit */
	function point(e: PointerEvent): void {
		const box = (e.currentTarget as HTMLElement).getBoundingClientRect();
		const part = (e.clientX - box.left) / box.width;
		picked = Math.min(last, Math.max(0, Math.floor(part * (last + 1))));
	}

	function onkeydown(e: KeyboardEvent): void {
		const step = { ArrowLeft: -1, ArrowRight: 1 }[e.key];
		if (!step) return;
		e.preventDefault();
		picked = Math.min(last, Math.max(0, (picked ?? (step > 0 ? -1 : last + 1)) + step));
	}
</script>

<figure class="font-body">
	<figcaption class="flex items-baseline gap-2">
		<span class="font-heading text-3xl font-bold">{total.toLocaleString($dateLocale)}</span>
		<span>{label}</span>
	</figcaption>
	{#if total > 0}
		<p class="mt-1 h-5 text-sm text-gray-600">
			{#if shown}<strong class="text-gray-900">{shown.total.toLocaleString($dateLocale)}</strong> · {name(
					shown
				)}{:else}{per}{/if}
		</p>
		<div
			class="mt-2 flex h-28 items-end gap-0.5 border-b border-gray-400"
			role="slider"
			aria-label="{label}, {per}"
			aria-valuemin={0}
			aria-valuemax={last}
			aria-valuenow={picked ?? last}
			aria-valuetext={readout(chart.columns[picked ?? last])}
			tabindex="0"
			{onkeydown}
			onblur={() => (picked = null)}
			onpointerdown={point}
			onpointermove={point}
			onpointerleave={() => (picked = null)}
		>
			{#each chart.columns as c, i (c.start.getTime())}
				<div
					class={[
						'flex h-full min-w-0 flex-1 items-end justify-center',
						picked === i && 'bg-gray-200'
					]}
				>
					{#if c.total > 0}
						<div
							class="w-full max-w-6 rounded-t bg-brand-primary"
							style:height="{(c.total / top) * 100}%"
							style:min-height="3px"
						></div>
					{/if}
				</div>
			{/each}
		</div>
		<p class="mt-1 flex justify-between text-xs text-gray-600">
			<span>{name(chart.columns[0])}</span>
			{#if last > 0}<span>{name(chart.columns[last])}</span>{/if}
		</p>
		<details class="mt-2 text-sm">
			<summary class="cursor-pointer text-gray-600">{m.activity_table()}</summary>
			<table class="mt-1 tabular-nums">
				<tbody>
					{#each chart.columns.filter((c) => c.total > 0) as c (c.start.getTime())}
						<tr>
							<th scope="row" class="pr-6 text-left font-normal">{name(c)}</th><td
								class="text-right"
							>
								{c.total}
							</td>
						</tr>
					{/each}
				</tbody>
			</table>
		</details>
	{/if}
</figure>
