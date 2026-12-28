<script lang="ts">
	import { onMount } from 'svelte';
	import SavedSearches from '#lib/components/SavedSearches.svelte';
	import RecordingRow from '#lib/components/RecordingRow.svelte';
	import { clock } from '#lib/clock.ts';
	import { goto } from '$app/navigation';
	import { resolve } from '$app/paths';
	import { page } from '$app/state';
	import { archive, groups, languages } from '#lib/api.ts';
	import type { MediaStore, Speaker } from '#lib/api.ts';
	import { currentUser, exhibitEnabled } from '#lib/stores.ts';
	import * as m from '#lib/i18n/messages.js';

	type Kind = 'audio' | 'video' | 'image';
	const KINDS: Kind[] = ['audio', 'video', 'image'];

	// The address holds the search, so Back, reload and a shared link all work
	const q = $derived(page.url.searchParams.get('q') ?? '');
	/** Chosen by touch on another page: everything of one speaker, or with one tag */
	const speaker = $derived(page.url.searchParams.get('speaker') ?? '');
	const language = $derived(page.url.searchParams.get('language') ?? '');
	const tag = $derived(page.url.searchParams.get('tag') ?? '');
	const year = $derived(page.url.searchParams.get('year') ?? '');
	const favourite = $derived(page.url.searchParams.has('favourite'));
	const only = $derived({ speaker, language, tag, year, favourite });

	type Only = {
		speaker: string;
		language: string;
		tag: string;
		year: string;
		favourite: boolean;
	};

	const isOnly = (o: Only): boolean =>
		Boolean(o.speaker || o.language || o.tag || o.year || o.favourite);
	const place = $derived(page.url.searchParams.get('in') ?? 'all');
	const kind = $derived(KINDS.find((k) => k === page.url.searchParams.get('kind')));
	let text = $state('');
	let results = $state<MediaStore[]>([]);
	let count = $state(0);
	let pages = $state(1);
	let hasMore = $state(false);
	let status = $state<'idle' | 'loading' | 'done' | 'failed'>('idle');
	/** Name of a chosen collection that the person is not in */
	let otherName = $state('');
	let latest = 0;

	/** What is spoken here; without the list, the choice is simply not there */
	let spoken = $state<Speaker[]>([]);
	onMount(async () => {
		spoken = await languages().then(
			(r) => r.data,
			() => []
		);
	});

	const mine = $derived($currentUser?.groups ?? []);
	const isOther = $derived(/^\d+$/.test(place) && !mine.some((g) => String(g.id) === place));

	$effect(() => {
		text = q;
		void run(q, place, kind, 1, only);
	});

	$effect(() => {
		if (!isOther) return;
		otherName = '';
		groups.get(Number(place)).then(
			({ data }) => (otherName = data.name),
			() => (otherName = place)
		);
	});

	async function run(
		word: string,
		where: string,
		type: Kind | undefined,
		number: number,
		only: Only
	): Promise<void> {
		latest += 1;
		const mark = latest;
		if (!word && !isOnly(only)) {
			status = 'idle';
			results = [];
			return;
		}
		status = 'loading';
		if (number === 1) results = [];
		try {
			const { data } = await archive.list({
				...(word ? { search: word } : {}),
				...(only.speaker ? { speaker: only.speaker } : {}),
				...(only.language ? { language: only.language } : {}),
				...(only.tag ? { tag: only.tag } : {}),
				...(only.year ? { year: only.year } : {}),
				...(only.favourite ? { favourite: 1 as const } : {}),
				page: number,
				...(type ? { mediaType: type } : {}),
				...(where === 'mine' ? { searchFrom: 'my_collections' } : {}),
				...(where === 'public' ? { searchFrom: 'public' } : {}),
				...(/^\d+$/.test(where)
					? { searchFrom: 'selected_collections', searchCollections: where }
					: {})
			});
			// A slow answer to an earlier search must not replace a newer one
			if (mark !== latest) return;
			results = [...results, ...data.results];
			count = data.count;
			pages = number;
			hasMore = data.next !== null;
			status = 'done';
		} catch {
			if (mark === latest) status = 'failed';
		}
	}

	function search(change: { q?: string; in?: string; kind?: string } & Partial<Only>): void {
		const next = { q: text.trim(), in: place, kind: kind ?? '', ...only, ...change };
		const params = new URLSearchParams();
		if (next.q) params.set('q', next.q);
		if (next.in !== 'all') params.set('in', next.in);
		if (next.kind) params.set('kind', next.kind);
		if (next.speaker) params.set('speaker', next.speaker);
		if (next.language) params.set('language', next.language);
		if (next.tag) params.set('tag', next.tag);
		if (next.year) params.set('year', next.year);
		if (next.favourite) params.set('favourite', '1');
		void goto(resolve(`search?${params.toString()}`), { reset: false });
	}
</script>

<svelte:head><title>{m.nav_explore()}</title></svelte:head>

<div class="mx-auto max-w-3xl px-4 py-6 font-body">
	<h1 class="mb-4 font-heading text-3xl font-bold tracking-tight">
		{speaker || language || tag || year || (favourite ? m.favourite_title() : m.nav_explore())}
	</h1>
	{#if isOnly(only)}
		<p class="mb-4">
			{speaker
				? m.search_only_speaker()
				: language
					? m.search_only_language()
					: tag
						? m.search_only_tag()
						: year
							? m.search_only_year()
							: m.favourite_note()}
			<button
				class="ml-2 underline"
				onclick={() => search({ speaker: '', language: '', tag: '', year: '', favourite: false })}
			>
				{m.search_show_all()}
			</button>
		</p>
	{/if}

	<form
		role="search"
		onsubmit={(e: SubmitEvent) => {
			e.preventDefault();
			search({});
		}}
	>
		<label for="search-text" class="mb-1 block">{m.search_label()}</label>
		<div class="flex gap-2">
			<input
				id="search-text"
				type="search"
				bind:value={text}
				placeholder={m.search_example()}
				class="field min-w-0 flex-1"
			/>
			<button type="submit" class="btn btn-main">{m.search_go()}</button>
		</div>
		<div class="mt-3 flex flex-wrap gap-4">
			<label class="min-w-0">
				{m.search_where()}
				<select
					value={place}
					onchange={(e: Event) => search({ in: (e.currentTarget as HTMLSelectElement).value })}
					class="field ml-1 max-w-56"
				>
					<option value="all">{m.search_everywhere()}</option>
					<option value="public">{m.search_public()}</option>
					{#if $currentUser}<option value="mine">{m.search_mine()}</option>{/if}
					{#if isOther}<option value={place}>{otherName}</option>{/if}
					{#each mine as g (g.id)}<option value={String(g.id)}>{g.name}</option>{/each}
				</select>
			</label>
			<label>
				{m.search_kind()}
				<select
					value={kind ?? ''}
					onchange={(e: Event) => search({ kind: (e.currentTarget as HTMLSelectElement).value })}
					class="field ml-1"
				>
					<option value="">{m.search_kind_all()}</option>
					<option value="audio">{m.search_kind_audio()}</option>
					<option value="video">{m.search_kind_video()}</option>
					<option value="image">{m.search_kind_image()}</option>
				</select>
			</label>
			{#if spoken.length > 1}
				<label>
					{m.search_language()}
					<select
						value={spoken.find((s) => s.name.toLowerCase() === language.toLowerCase())?.name ?? ''}
						onchange={(e: Event) =>
							search({ language: (e.currentTarget as HTMLSelectElement).value })}
						class="field ml-1 max-w-56"
					>
						<option value="">{m.search_language_all()}</option>
						{#each spoken as s (s.name)}<option>{s.name}</option>{/each}
					</select>
				</label>
			{/if}
		</div>
	</form>

	{#if $currentUser}
		<SavedSearches query={status === 'done' ? page.url.searchParams.toString() : ''} />
	{/if}

	{#if status === 'idle'}
		<ul class="mt-8 grid gap-4 sm:grid-cols-2">
			<li>
				<a href={resolve('groups')} class="card block p-5 text-lg font-semibold hover:underline">
					{m.nav_collections()}
				</a>
			</li>
			{#if $exhibitEnabled}<li>
					<a
						href={resolve('exhibits')}
						class="card block p-5 text-lg font-semibold hover:underline"
					>
						{m.nav_exhibits()}
					</a>
				</li>{/if}
		</ul>
	{/if}

	<div class="mt-6" aria-live="polite">
		{#if status === 'failed'}
			<p role="alert" class="text-red-700">{m.search_failed()}</p>
		{:else if status === 'loading' && results.length === 0}
			<p>{m.search_loading()}</p>
		{:else if status === 'done' && count === 0}
			<p>{m.search_none()}</p>
		{:else if results.length > 0}
			<p class="text-gray-700">
				{count === 1 ? m.search_one() : m.search_many({ count: String(count) })}
			</p>
		{/if}
	</div>

	<ul class="mt-2 divide-y divide-gray-300">
		{#each results as r (r.uuid)}
			<RecordingRow recording={r} href={resolve(`groups/${r.group.id}/media/${r.uuid}`)}>
				{#each r.said ?? [] as said (said.start)}
					<a
						class="mt-1 block py-1 underline-offset-2 hover:underline"
						href={resolve(`groups/${r.group.id}/media/${r.uuid}?t=${Math.floor(said.start)}`)}
						aria-label="{m.words_said_at({ time: clock(said.start) })}: {said.text}"
					>
						<span class="mr-1 bg-gray-900 px-2 py-0.5 text-sm text-white">
							▶ {clock(said.start)}
						</span>
						“{said.text}”
					</a>
				{/each}
			</RecordingRow>
		{/each}
	</ul>
	{#if hasMore && results.length > 0}
		<button
			class="btn mt-4 w-full"
			disabled={status === 'loading'}
			onclick={() => void run(q, place, kind, pages + 1, only)}
		>
			{m.search_more()}
		</button>
	{/if}
</div>
