<script lang="ts">
	import { stats } from '#lib/api.ts';
	import type { HealthRow } from '#lib/api.ts';
	import { resolve } from '$app/paths';
	import { dateLocale } from '#lib/stores.ts';
	import * as m from '#lib/i18n/messages.js';

	let rows = $state<HealthRow[] | null>(null);
	let failed = $state(false);

	async function load(): Promise<void> {
		failed = false;
		try {
			rows = (await stats.health()).data;
		} catch {
			failed = true;
		}
	}
	void load();

	/** What it is, and what it means or what to do when it is not good */
	const WORDS: Record<
		HealthRow['name'],
		{
			name: () => string;
			good: (r: HealthRow) => string;
			bad: (r: HealthRow) => string;
			off?: () => string;
		}
	> = {
		storage: { name: m.health_storage, good: m.health_storage_good, bad: m.health_storage_bad },
		worker: {
			name: m.health_worker,
			good: (r) =>
				r.number ? m.health_worker_waiting({ count: String(r.number) }) : m.health_worker_good(),
			bad: m.health_worker_bad
		},
		conversions: {
			name: m.health_conversions,
			good: m.health_conversions_good,
			bad: (r) =>
				r.number === undefined
					? m.health_unknown()
					: m.health_conversions_bad({ count: String(r.number) })
		},
		disk: {
			name: m.health_disk,
			good: (r) => m.health_disk_free({ percent: String(r.number) }),
			bad: (r) =>
				r.number === undefined
					? m.health_unknown()
					: m.health_disk_bad({ percent: String(r.number) })
		},
		files: {
			name: m.health_files,
			good: (r) => m.health_files_good({ count: String(r.number) }),
			bad: (r) =>
				r.number === undefined
					? m.health_unknown()
					: m.health_files_bad({ count: String(r.number) }),
			off: m.health_files_off
		},
		backup: {
			name: m.health_backup,
			good: (r) => m.health_backup_good({ date: when(r) }),
			bad: (r) => {
				if (!r.at) return m.health_backup_never();
				return r.number
					? m.health_backup_part({ date: when(r), count: String(r.number) })
					: m.health_backup_bad({ date: when(r) });
			},
			off: m.health_backup_off
		},
		email: {
			name: m.health_email,
			good: m.health_email_good,
			bad: m.health_unknown,
			off: m.health_email_off
		}
	};
	const when = (r: HealthRow) =>
		new Date(r.at ?? 0).toLocaleString($dateLocale, { dateStyle: 'medium', timeStyle: 'short' });
	const words = (r: HealthRow) =>
		(r.state === 'off' ? WORDS[r.name].off?.() : WORDS[r.name][r.state](r)) ?? '';
	const size = (bytes: number) =>
		new Intl.NumberFormat($dateLocale, {
			style: 'unit',
			unit: 'megabyte',
			maximumFractionDigits: 1
		}).format(bytes / 1_000_000);
	const MARK = {
		good: { sign: '✓', color: 'bg-green-700' },
		bad: { sign: '!', color: 'bg-red-700' },
		off: { sign: '–', color: 'bg-gray-500' }
	};
</script>

<section id="health" class="mb-8 font-body">
	<h2 class="font-heading text-2xl font-bold">{m.health_title()}</h2>
	{#if failed}
		<p role="alert" class="mt-3 text-red-700">
			{m.health_failed()}
			<button class="underline" onclick={() => void load()}>{m.activity_again()}</button>
		</p>
	{:else if !rows}
		<p class="mt-3 text-gray-600">{m.activity_loading()}</p>
	{:else}
		<ul class="mt-3 divide-y divide-gray-300">
			{#each rows as row (row.name)}
				<li class="flex items-start gap-3 py-3">
					<span
						aria-hidden="true"
						class="flex h-7 w-7 shrink-0 items-center justify-center rounded-full font-bold text-white {MARK[
							row.state
						].color}"
					>
						{MARK[row.state].sign}
					</span>
					<div class="min-w-0">
						<strong>{WORDS[row.name].name()}</strong><br />{words(row)}
						{#if row.items?.length}
							{#if row.name === 'disk'}<p class="mt-2 text-sm">{m.health_largest()}</p>{/if}
							<ul class="mt-1 text-sm">
								{#each row.items as item}
									<li class="break-words">
										{size(item.size)} ·

										{#if item.link}
											<a class="underline" href="{resolve('')}{item.link.slice(1)}">
												{item.recording}
											</a>, {item.collection}
										{:else}
											{m.health_closed()}, {item.collection}
										{/if}
									</li>
								{/each}
							</ul>
						{/if}
					</div>
				</li>
			{/each}
		</ul>
	{/if}
</section>
