<script lang="ts">
	import { onDestroy, onMount } from 'svelte';
	import { importexport } from '#lib/api.ts';
	import type { IERequest, ImportScope } from '#lib/api.ts';
	import ExportButton from '#lib/components/ExportButton.svelte';
	import { canAdd, currentUser, dateLocale } from '#lib/stores.ts';
	import * as m from '#lib/i18n/messages.js';
	import { whileWorking } from '#lib/shared-phone.ts';
	import { forgetUpload, sendInParts, WORTH_PARTS } from '#lib/upload-parts.ts';

	let requests = $state<IERequest[] | null>(null);
	let listError = $state(false);
	let input = $state<HTMLInputElement>();
	let files = $state<FileList | null>(null);
	/** "auto", "new", or the number of a collection */
	let target = $state('auto');
	let share = $state(0);
	const gone = new AbortController();
	let name = $state('');
	let makePublic = $state(false);
	let busy = $state(false);
	let error = $state('');
	let removeFailed = $state(false);
	let timer: ReturnType<typeof setTimeout> | undefined;

	const targets = $derived($currentUser?.groups.filter((g) => $canAdd(g.id)) ?? []);

	async function load(): Promise<void> {
		clearTimeout(timer);
		try {
			requests = (await importexport.listRequests()).data.results;
			listError = false;
		} catch {
			listError = true;
		}
		if (requests?.some((r) => !r.is_complete)) timer = setTimeout(() => void load(), 5_000);
	}

	onMount(() => void load());
	onDestroy(() => {
		clearTimeout(timer);
		gone.abort();
	});

	async function send(): Promise<void> {
		const file = files?.[0];
		if (!file) return;
		busy = true;
		error = '';
		const scope: ImportScope =
			target === 'new'
				? { type: 'group', is_public: makePublic, ...(name.trim() ? { name: name.trim() } : {}) }
				: target === 'auto'
					? { type: 'auto' }
					: { type: 'archive', import_into_group: Number(target) };
		try {
			// A whole collection is larger than what a server takes in one piece
			const large = file.size > WORTH_PARTS;
			share = 0;
			const what = large
				? await whileWorking(sendInParts(file, gone.signal, (p) => (share = p.share)))
				: file;
			await importexport.requestImport(what, scope);
			if (large) forgetUpload(file);
			files = null;
			if (input) input.value = '';
			name = '';
			await load();
		} catch {
			error = m.import_failed();
		} finally {
			busy = false;
		}
	}

	async function remove(r: IERequest): Promise<void> {
		removeFailed = false;
		try {
			await importexport.remove(r.request_id);
			requests = requests?.filter((other) => other !== r) ?? null;
		} catch {
			removeFailed = true;
		}
	}

	function outcome(r: IERequest): string {
		if (!r.is_complete) return m.files_waiting();
		const { new: made, new_notes: notes, known } = r.ie_metadata;
		if (r.is_authorized && r.request_type === 'import' && made !== undefined)
			return m.files_import_count({
				new: String(made),
				notes: String(notes),
				known: String(known)
			});
		if (r.is_authorized)
			return r.request_type === 'import' ? m.files_import_done() : m.files_done();
		if (r.detail === 'bad_file') return m.files_bad_file();
		if (r.detail === 'gone') return m.files_gone();
		if (r.detail === 'not_allowed') return m.files_not_allowed();
		return m.files_failed();
	}
</script>

<section id="files" class="mt-12 border-t-2 border-gray-900 pt-6 font-body">
	<h2 class="mb-1 font-heading text-2xl font-black tracking-tight">{m.files_title()}</h2>
	<p class="mb-4 text-gray-700">{m.files_note()}</p>

	<form
		class="mb-6 space-y-3 border border-gray-300 p-4"
		onsubmit={(e: SubmitEvent) => {
			e.preventDefault();
			void send();
		}}
	>
		<h3 class="font-heading text-lg font-bold">{m.import_title()}</h3>
		<label class="block">
			{m.import_file()}
			<input type="file" accept=".tar" bind:this={input} bind:files class="mt-1 block w-full" />
		</label>
		<label class="block">
			{m.import_target()}
			<select
				bind:value={target}
				class="mt-1 block w-full border border-gray-400 bg-white px-3 py-2"
			>
				<option value="auto">{m.import_auto()}</option>
				<option value="new">{m.import_new()}</option>
				{#each targets as g (g.id)}<option value={String(g.id)}>{g.name}</option>{/each}
			</select>
		</label>
		{#if target === 'auto'}<p class="text-sm text-gray-700">{m.import_auto_note()}</p>{/if}
		{#if target === 'new'}
			<label class="block">
				{m.import_name()}
				<input
					type="text"
					maxlength="100"
					bind:value={name}
					class="mt-1 block w-full border border-gray-400 px-3 py-2"
				/>
			</label>
			<label class="flex items-center gap-2">
				<input type="checkbox" bind:checked={makePublic} class="h-5 w-5" />
				{m.import_public()}
			</label>
		{/if}
		<button
			type="submit"
			disabled={busy || !files?.length}
			class="bg-brand-primary px-4 py-2 text-white disabled:opacity-50"
		>
			{busy
				? share
					? m.import_percent({ percent: String(Math.round(share * 100)) })
					: m.import_sending()
				: m.import_send()}
		</button>
		{#if error}<p role="alert" class="text-red-700">{error}</p>{/if}
	</form>

	{#if $currentUser?.groups.length}
		<div class="mb-6">
			<ExportButton
				kind="folders"
				label={m.takeout_all()}
				class="border border-gray-900 px-4 py-2 hover:bg-gray-900 hover:text-white"
				onasked={() => void load()}
			/>
			<p class="mt-1 text-sm text-gray-700">{m.takeout_folders()}. {m.takeout_folders_note()}</p>
		</div>
	{/if}

	<h3 class="font-heading text-lg font-bold">{m.files_list()}</h3>
	{#if removeFailed}<p role="alert" class="text-red-700">{m.files_remove_failed()}</p>{/if}
	{#if listError}
		<p role="alert" class="text-red-700">{m.files_list_failed()}</p>
	{:else if requests?.length === 0}
		<p class="text-gray-600">{m.files_none()}</p>
	{:else if requests}
		<ul class="divide-y divide-gray-300" aria-live="polite">
			{#each requests as r (r.request_id)}
				<li class="flex flex-wrap items-baseline justify-between gap-x-4 py-2">
					<span>
						{r.request_type === 'import' ? m.files_import() : m.files_export()}
						<span class="text-sm text-gray-600">
							{new Date(r.requested_at).toLocaleString($dateLocale, {
								dateStyle: 'medium',
								timeStyle: 'short'
							})}
						</span>
					</span>
					<span class="flex items-baseline gap-4">
						{#if r.is_complete && r.is_authorized && r.request_type === 'export' && r.requested_file}
							<a href={r.requested_file} download class="underline">{m.files_download()}</a>
						{:else}
							<span class={r.is_complete && !r.is_authorized ? 'text-red-700' : 'text-gray-700'}>
								{outcome(r)}
							</span>
						{/if}
						{#if r.is_complete}
							<button
								type="button"
								class="text-sm text-gray-700 underline"
								onclick={() => void remove(r)}
							>
								{m.files_remove()}
							</button>
						{/if}
					</span>
				</li>
			{/each}
		</ul>
	{/if}
</section>
