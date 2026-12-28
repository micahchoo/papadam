<script lang="ts">
	import { groups, isAxiosError } from '#lib/api.ts';
	import type { TableAnswer, TableProblem } from '#lib/api.ts';
	import * as m from '#lib/i18n/messages.js';

	const { groupId, onstored }: { groupId: number; onstored: () => Promise<void> } = $props();
	const look =
		'inline-block cursor-pointer border border-gray-900 px-4 py-2 hover:bg-gray-900 hover:text-white disabled:opacity-50';

	let file = $state<File | null>(null);
	let answer = $state<TableAnswer | null>(null);
	let busy = $state(false);
	let error = $state('');

	const COLUMN: Record<string, () => string> = {
		Name: m.upload_name,
		Speaker: m.table_speaker,
		'When it was': m.table_when,
		'Where it was': m.place_name,
		Description: m.table_description,
		Tags: m.tags_title
	};
	const PROBLEM: Record<TableProblem, () => string> = {
		not_found: m.table_not_found,
		double: m.table_double,
		twice: m.table_twice,
		bad_date: m.table_bad_date,
		too_long: m.table_too_long,
		not_yours: m.table_not_yours
	};

	async function run(action: () => Promise<void>): Promise<void> {
		busy = true;
		error = '';
		try {
			await action();
		} catch (err) {
			const said =
				isAxiosError(err) && err.response?.status === 400
					? (err.response.data as { file?: string | string[] }).file
					: undefined;
			const code = Array.isArray(said) ? said[0] : said;
			error =
				code === 'too_long' ? m.table_too_big() : code ? m.table_not_a_table() : m.error_generic();
		} finally {
			busy = false;
		}
	}

	const take = () =>
		run(async () => {
			const url = URL.createObjectURL((await groups.table(groupId)).data);
			const link = document.createElement('a');
			link.href = url;
			link.download = 'recordings.csv';
			link.click();
			setTimeout(() => URL.revokeObjectURL(url), 10_000);
		});

	function bring(event: Event & { currentTarget: HTMLInputElement }): void {
		file = event.currentTarget.files?.[0] ?? null;
		// The same file can be chosen again after it was corrected
		event.currentTarget.value = '';
		answer = null;
		const chosen = file;
		if (chosen)
			void run(async () => void (answer = (await groups.sendTable(groupId, chosen, false)).data));
	}

	const store = () =>
		run(async () => {
			if (!file) return;
			answer = (await groups.sendTable(groupId, file, true)).data;
			await onstored();
		});
</script>

<details class="my-4">
	<summary class="cursor-pointer">{m.table_title()}</summary>
	<div class="mt-3 space-y-4">
		<div>
			<button class={look} disabled={busy} onclick={() => void take()}>{m.table_get()}</button>
			<p class="mt-1 text-sm text-gray-700">{m.table_get_note()}</p>
		</div>
		<label class="{look} focus-within:ring-2">
			{m.table_send()}
			<input
				type="file"
				accept=".csv,.tsv,.txt,text/csv"
				class="sr-only"
				disabled={busy}
				onchange={bring}
			/>
		</label>
		{#if busy}<p role="status">{m.activity_loading()}</p>{/if}
		{#if error}<p role="alert" class="text-red-700">{error}</p>{/if}
		{#if answer}
			{#if answer.stored}
				<p role="status" class="font-bold text-green-700">
					✓ {m.table_stored({ count: String(answer.changed.length) })}
				</p>
			{:else if answer.changed.length === 0}
				<p role="status">{m.table_same()}</p>
			{:else}
				<p role="status" class="font-bold">
					{m.table_looks({ count: String(answer.changed.length) })}
				</p>
				<ul class="max-h-96 divide-y divide-gray-200 overflow-y-auto border-y border-gray-300">
					{#each answer.changed as row (row.uuid)}
						<li class="break-words py-2">
							<strong>{row.name}</strong>
							{#each row.changes as change}
								<p class="text-sm">
									{COLUMN[change.what]?.() ?? change.what}:
									<del class="text-gray-600">{change.old.slice(0, 120) || m.table_empty()}</del>
									→ <ins class="font-bold no-underline">{change.new.slice(0, 120)}</ins>
								</p>
							{/each}
						</li>
					{/each}
				</ul>
				<button
					class="bg-brand-primary px-5 py-3 text-white disabled:opacity-50"
					disabled={busy}
					onclick={() => void store()}
				>
					{m.table_store()}
				</button>
			{/if}
			{#if answer.problems.length}
				<div class="border-l-4 border-red-700 pl-3">
					<p>{m.table_problems()}</p>
					<ul class="mt-1 text-sm">
						{#each answer.problems as p (p.row)}<li class="break-words">
								{m.table_row({ row: String(p.row) })}, {p.name}: {PROBLEM[p.problem]()}
							</li>{/each}
					</ul>
				</div>
			{/if}
		{/if}
	</div>
</details>
