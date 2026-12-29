<script lang="ts">
	import { onMount } from 'svelte';
	import { resolve } from '$app/paths';
	import { page } from '$app/state';
	import { groups } from '#lib/api.ts';
	import type { Group, Licence, MediaStore, SameForMany, Tag } from '#lib/api.ts';
	import AddToList from '#lib/components/AddToList.svelte';
	import LanguageField from '#lib/components/LanguageField.svelte';
	import SpeakerField from '#lib/components/SpeakerField.svelte';
	import WhenField from '#lib/components/WhenField.svelte';
	import * as m from '#lib/i18n/messages.js';
	import { allRecordings } from '#lib/keep.ts';
	import { LICENCES } from '#lib/licences.ts';
	import { canChange } from '#lib/stores.ts';

	/** Pick several recordings, then act once */
	const groupId = $derived(Number(page.params['id'] ?? 0));

	/** What this page shows, or finds a recording by */
	type Row = Pick<
		MediaStore,
		'uuid' | 'name' | 'speaker' | 'language' | 'happened' | 'created_by'
	> & { tags: Pick<Tag, 'name'>[] };

	let group = $state.raw<Group | null>(null);
	let recordings = $state.raw<Row[]>([]);
	let status = $state<'loading' | 'ready' | 'failed'>('loading');
	let wanted = $state('');
	let chosen = $state<string[]>([]);

	async function load(): Promise<void> {
		[group, recordings] = await Promise.all([
			groups.get(groupId).then((r) => r.data),
			allRecordings(groupId)
		]);
	}
	onMount(() =>
		load().then(
			() => (status = 'ready'),
			() => (status = 'failed')
		)
	);

	/** Others would be refused, and then nothing changes at all */
	const mine = $derived(recordings.filter((r) => $canChange(groupId, r.created_by?.id)));
	const shown = $derived.by(() => {
		const word = wanted.trim().toLowerCase();
		return mine.filter((r) =>
			[r.name, r.speaker, r.language, r.happened, ...r.tags.map((t) => t.name)].some((t) =>
				t?.toLowerCase().includes(word)
			)
		);
	});

	/** Not bind:group: that forgets what a search hides */
	const toggle = (uuid: string): void => {
		chosen = chosen.includes(uuid) ? chosen.filter((u) => u !== uuid) : [...chosen, uuid];
	};

	// ── The same for all of them ─────────────────────────────────────────────
	let speaker = $state('');
	let language = $state('');
	let happened = $state('');
	let where = $state('');
	let tag = $state('');
	let licence = $state<Licence>('');
	let round = $state(0);
	let busy = $state(false);
	let said = $state('');
	let failed = $state(false);

	const changes = $derived(
		Object.fromEntries(
			Object.entries({ speaker, language, happened, place: where, tag, licence })
				.map(([name, value]) => [name, value.trim()])
				.filter(([, value]) => value)
		) as SameForMany
	);

	/**
	 * The server changes all of them or none, and only what was sent. So the rows can
	 * change here: to read a large collection again takes many requests.
	 */
	function showChange(uuids: Set<string>, { tag: typed, ...same }: SameForMany): void {
		const added = typed?.toLowerCase(); // as the server writes a tag
		recordings = recordings.map((r) => {
			if (!uuids.has(r.uuid)) return r;
			const isNew = added && !r.tags.some((t) => t.name === added);
			return { ...r, ...same, tags: isNew ? [...r.tags, { name: added }] : r.tags };
		});
	}

	async function change(e: SubmitEvent): Promise<void> {
		e.preventDefault();
		busy = true;
		failed = false;
		said = '';
		// What was sent: the person can go on typing before the answer
		const [uuids, sent] = [chosen, changes];
		try {
			const { data } = await groups.changeMany(groupId, uuids, sent);
			showChange(new Set(uuids), sent);
			said = m.choose_done({ count: String(data.changed) });
			speaker = language = happened = where = tag = licence = '';
			chosen = [];
			round += 1; // the field for the date keeps its own parts
		} catch {
			failed = true;
		} finally {
			busy = false;
		}
	}
</script>

<svelte:head><title>{m.choose_title()}</title></svelte:head>

<div class="mx-auto max-w-3xl px-4 py-6 font-body">
	<a href={resolve(`groups/${groupId}?part=care`)} class="underline">
		&larr; {group?.name ?? m.back_button()}
	</a>
	<h1 class="mt-3">{m.choose_title()}</h1>
	<p class="mt-2">{m.choose_how()}</p>

	{#if status === 'loading'}
		<p class="mt-4">{m.activity_loading()}</p>
	{:else if status === 'failed'}
		<p role="alert" class="mt-4 text-red-700">{m.collection_failed()}</p>
	{:else if mine.length === 0}
		<p class="mt-4">{m.collection_empty()}</p>
	{:else}
		<label class="mt-4 block">
			{m.choose_find()}
			<input type="search" bind:value={wanted} class="field mt-1 block w-full" />
		</label>
		<div class="mt-3 flex flex-wrap gap-3">
			<button
				class="btn"
				disabled={shown.length === 0}
				onclick={() => (chosen = [...new Set([...chosen, ...shown.map((r) => r.uuid)])])}
			>
				{m.choose_all({ count: String(shown.length) })}
			</button>
			<button class="btn" disabled={chosen.length === 0} onclick={() => (chosen = [])}>
				{m.choose_none()}
			</button>
		</div>
		<ul class="my-4 max-h-96 overflow-y-auto rounded-card border border-line bg-surface">
			{#each shown as r (r.uuid)}
				<li class="border-b border-line last:border-0">
					<label class="flex min-h-14 cursor-pointer items-center gap-4 px-4 py-2">
						<input
							type="checkbox"
							class="h-6 w-6 shrink-0"
							checked={chosen.includes(r.uuid)}
							onchange={() => toggle(r.uuid)}
						/>
						<span class="min-w-0 break-words">
							{r.name}
							<span class="block text-gray-600">
								{[r.speaker, r.language, ...r.tags.map((t) => t.name)].filter(Boolean).join(' · ')}
							</span>
						</span>
					</label>
				</li>
			{:else}
				<li class="p-4">{m.search_none()}</li>
			{/each}
		</ul>

		{#if said}<p role="status" class="mb-4 text-green-800">{said}</p>{/if}
		<p class="font-semibold" aria-live="polite">
			{m.choose_count({ count: String(chosen.length) })}
		</p>
		{#if chosen.length}
			<div class="tools mt-3">
				<AddToList recordings={chosen} />
				<p>
					<a href={resolve(`groups/${groupId}/paper?of=${chosen.join(',')}`)}>{m.proof_paper()}</a>
				</p>
			</div>
			<form class="card mt-3 p-5" onsubmit={(e: SubmitEvent) => void change(e)}>
				<h2>{m.choose_same()}</h2>
				<p class="mb-4 text-gray-600">{m.choose_empty()}</p>
				<SpeakerField bind:value={speaker} {groupId} />
				<LanguageField bind:value={language} {groupId} />
				{#key round}<WhenField bind:value={happened} />{/key}
				<label class="mb-4 block">
					{m.place_name()}
					<input bind:value={where} maxlength="120" class="field mt-1 block w-full" />
				</label>
				<label class="mb-4 block">
					{m.choose_tag()}
					<input bind:value={tag} maxlength="100" class="field mt-1 block w-full" />
				</label>
				<label class="mb-4 block">
					{m.licence_label()}
					<select bind:value={licence} class="field mt-1 block w-full">
						<option value="">–</option>
						{#each Object.entries(LICENCES).filter(([v]) => v) as [value, name] (value)}
							<option {value}>{name()}</option>
						{/each}
					</select>
				</label>
				{#if failed}<p role="alert" class="mb-3 text-red-700">{m.choose_failed()}</p>{/if}
				<button class="btn btn-main" disabled={busy || Object.keys(changes).length === 0}>
					{m.choose_do({ count: String(chosen.length) })}
				</button>
			</form>
		{/if}
	{/if}
</div>
