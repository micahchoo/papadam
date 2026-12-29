<script lang="ts">
	import { partIn, partsOfCollection } from '#lib/parts.ts';
	import Parts from '#lib/components/Parts.svelte';
	import CollectionPanel from '#lib/components/CollectionPanel.svelte';
	import SyncPanel from '#lib/components/SyncPanel.svelte';
	import RecordingRow from '#lib/components/RecordingRow.svelte';
	import Drawer from '#lib/components/Drawer.svelte';
	import CopyText from '#lib/components/CopyText.svelte';
	import { harvestAddress, podcastAddress } from '#lib/api.ts';
	import DOMPurify from 'dompurify';
	import { onMount } from 'svelte';
	import { goto } from '$app/navigation';
	import { resolve } from '$app/paths';
	import { page } from '$app/state';
	import { archive, auth, groups, isAxiosError, stats, things } from '#lib/api.ts';
	import type { Group, ListOrder, MediaStore, PaginatedResponse, PartCounts } from '#lib/api.ts';
	import ThingsPart from '#lib/components/ThingsPart.svelte';
	import ToDoList from '#lib/components/ToDoList.svelte';
	import { selectedGroup, groupMediaList, canAdd, currentUser } from '#lib/stores.ts';

	import { allRecordings, keptCollection, recordingsPage } from '#lib/keep.ts';
	import { playInRow } from '#lib/queue.ts';
	import * as m from '#lib/i18n/messages.js';
	import KeepPanel from '#lib/components/KeepPanel.svelte';
	import ActivityList from '#lib/components/ActivityList.svelte';
	import ActivityPanel from '#lib/components/ActivityPanel.svelte';
	import Mark from '#lib/components/Mark.svelte';
	import MarkPanel from '#lib/components/MarkPanel.svelte';
	import AskToJoin from '#lib/components/AskToJoin.svelte';
	import BinPanel from '#lib/components/BinPanel.svelte';
	import FillTable from '#lib/components/FillTable.svelte';
	import TakeOut from '#lib/components/TakeOut.svelte';
	import YearsPanel from '#lib/components/YearsPanel.svelte';
	import SpeakersPanel from '#lib/components/SpeakersPanel.svelte';
	import TagPictures from '#lib/components/TagPictures.svelte';
	import TagsPanel from '#lib/components/TagsPanel.svelte';
	import MembersPanel from '#lib/components/MembersPanel.svelte';
	import UploadMediaModal from '#lib/components/UploadMediaModal.svelte';
	import SearchSort from '#lib/components/SearchSort.svelte';

	let error = $state('');
	let isPrivate = $state(false);
	let loading = $state(true);
	let showUploadModal = $state(page.url.searchParams.has('add'));
	let sortedRecordings = $state<MediaStore[]>([]);
	let filteredRecordings = $state<MediaStore[]>([]);
	let hasMore = $state(false);
	let currentPage = $state(1);
	let loadingMore = $state(false);
	let loadMoreError = $state<string | null>(null);

	let takeOpen = $state(false);

	let joining = $state(false);
	let joinError = $state('');

	const isMember = $derived($selectedGroup?.users.some((u) => u.id === $currentUser?.id) ?? false);
	const keepers = $derived($selectedGroup?.users.filter((u) => u.role === 'keeper') ?? []);
	const canManage = $derived(
		keepers.some((u) => u.id === $currentUser?.id) ||
			(($currentUser?.is_superuser ?? false) && keepers.length === 0)
	);

	const mayAdd = $derived($selectedGroup ? $canAdd($selectedGroup.id) : false);
	/** Without the counts the page still works: the parts are then only for who may add */
	let counts = $state<PartCounts>({ things: 0, to_do: 0, open: 0 });
	const parts = $derived(
		partsOfCollection({ things: counts.things, toDo: counts.to_do, mayAdd: isMember && mayAdd })
	);
	const wanted = $derived(page.url.searchParams.get('part'));
	const care = $derived(wanted === 'care' && (isMember || canManage));
	const part = $derived(care ? 'care' : partIn(parts, wanted));

	/** Show the new list of people. A new role of this person also brings other rights. */
	async function membersChanged(group: Group): Promise<void> {
		selectedGroup.set(group);
		const now = group.users.find((u) => u.id === $currentUser?.id)?.role;
		const before = $currentUser?.groups.find((g) => g.id === group.id)?.role;
		if (now !== before) currentUser.set((await auth.me()).data);
	}

	async function join(): Promise<void> {
		joining = true;
		joinError = '';
		try {
			await membersChanged((await groups.join(groupId)).data);
		} catch {
			joinError = m.collections_join_error();
		} finally {
			joining = false;
		}
	}

	const groupId = $derived(parseInt(page.params['id'] ?? '0', 10));

	/** The order of the menu, and that of the pages we have. The server knows two of the four. */
	let order = $state<ListOrder>('newest');
	let pagesFrom: 'newest' | 'oldest' = 'newest';
	let turn = 0;

	async function askPage(nr: number): Promise<{ results: MediaStore[]; more: boolean }> {
		// Without the order it is the address that keep.ts saves
		if (pagesFrom === 'oldest') return pageOf((await recordingsPage(groupId, nr)).data);
		try {
			const { data } = await archive.list({
				searchFrom: 'selected_collections',
				searchCollections: String(groupId),
				order: 'newest',
				...(nr > 1 ? { page: nr } : {})
			});
			return pageOf(data);
		} catch (err) {
			// No network: a kept collection is whole, but the oldest come first
			if ((isAxiosError(err) && err.response) || !(await keptCollection(groupId))) throw err;
			return { results: await allRecordings(groupId), more: false };
		}
	}
	const pageOf = (data: PaginatedResponse<MediaStore>) => ({
		results: data.results,
		more: data.next !== null
	});

	/** Puts a page in the list, unless a later question has made it old */
	async function show(nr: number): Promise<void> {
		const mine = ++turn;
		const { results, more } = await askPage(nr).finally(() => {
			if (mine === turn) loadingMore = false;
		});
		if (mine !== turn) return;
		groupMediaList.update((list) => {
			if (nr === 1) return results;
			// Each new recording moves the pages: the last of one is the first of the next
			const here = new Set(list.map((r) => r.uuid));
			return [...list, ...results.filter((r) => !here.has(r.uuid))];
		});
		hasMore = more;
		currentPage = nr;
	}

	/** The first page, from the start */
	const loadMedia = (): Promise<void> => show(1);

	/** When all recordings are here, or for a name, SearchSort puts what is here in order */
	function orderChanged(wanted: ListOrder): void {
		if (wanted === 'ascending' || wanted === 'descending') return;
		if (!hasMore || wanted === pagesFrom) return;
		pagesFrom = wanted;
		currentPage = 0;
		void loadMore();
	}

	onMount(async () => {
		void things.parts(groupId).then(
			({ data }) => (counts = data),
			() => undefined
		);
		try {
			const [groupResp] = await Promise.all([groups.get(groupId), loadMedia()]);
			selectedGroup.set(groupResp.data);
		} catch (err) {
			// The server says no to a person it knows: it is private
			isPrivate = $currentUser !== null && isAxiosError(err) && err.response?.status === 403;
			error = m.collection_failed();
		} finally {
			loading = false;
		}
	});

	let gathering = $state(false);
	let playAllFailed = $state(false);

	/** Like a radio station of the collection. A hard story waits until a person chooses it. */
	async function playAll(): Promise<void> {
		gathering = true;
		playAllFailed = false;
		try {
			const all = await allRecordings(groupId);

			playInRow(
				all
					.filter((r) => r.upload && !r.warning && /^(audio|video)\//.test(r.file_extension))
					.map((r) => ({ uuid: r.uuid, name: r.name, group: groupId }))
			);
		} catch {
			playAllFailed = true;
		} finally {
			gathering = false;
		}
	}

	async function loadMore(): Promise<void> {
		loadingMore = true;
		loadMoreError = null;
		const mine = turn + 1;
		try {
			await show(currentPage + 1);
		} catch {
			if (mine === turn) loadMoreError = m.collections_load_more_error();
		}
	}

	function retryLoadMore(): void {
		loadMoreError = null;
		void loadMore();
	}
</script>

<div class="mx-auto max-w-3xl px-4 py-6">
	{#if isPrivate}
		<AskToJoin {groupId} />
	{:else if error}
		<p class="text-red-700">{error}</p>
	{:else if loading}
		<p class="text-gray-500">{m.activity_loading()}</p>
	{:else if $selectedGroup}
		<!-- Masthead-style collection header -->
		<header>
			<div class="flex items-center gap-4">
				<Mark group={$selectedGroup} class="h-20 w-20 shrink-0 overflow-hidden rounded-card" />
				<h1 class="min-w-0 break-words font-heading text-2xl font-bold tracking-tight">
					{$selectedGroup.name}
				</h1>
			</div>
			<p class="mt-2 max-w-2xl font-body text-gray-600">
				{@html DOMPurify.sanitize($selectedGroup.description)}
			</p>
			{#if $groupMediaList.length || isMember || canManage}
				<div class="mt-4 flex flex-wrap gap-3" data-sveltekit-replacestate data-sveltekit-noscroll>
					{#if $groupMediaList.length}
						<button class="btn btn-main" disabled={gathering} onclick={() => void playAll()}>
							▶ {m.queue_play_all()}
						</button>
					{/if}
					{#if isMember && mayAdd}
						<a href={resolve(`record?in=${groupId}`)} class="btn">
							<span class="mr-2 h-3 w-3 shrink-0 rounded-full bg-red-700" aria-hidden="true"></span>
							{m.nav_record()}
						</a>
						<button class="btn" onclick={() => (showUploadModal = true)}>{m.upload_title()}</button>
					{/if}
					{#if isMember || canManage}
						<a
							href={resolve(`groups/${groupId}${care ? '' : '?part=care'}`)}
							class={['btn large-hides', care && 'font-bold']}
							aria-expanded={care}
						>
							{m.part_care()}
						</a>
					{/if}
				</div>
				{#if playAllFailed}<p role="alert" class="mt-1 font-body text-red-700">
						{m.queue_failed()}
					</p>{/if}
			{/if}

			{#if !$currentUser}
				<p class="mt-4 font-body">
					{m.collection_visitor_note()}
					<a href={resolve('auth/login')} class="underline">{m.collections_login_to_join()}</a>
				</p>
			{:else if !isMember}
				<div class="mt-4 flex flex-wrap items-center gap-3 font-body">
					<button onclick={() => void join()} disabled={joining} class="btn">
						{joining ? m.collections_joining() : m.collections_join()}
					</button>
					<span>{m.collection_visitor_note()}</span>
				</div>
				{#if joinError}<p role="alert" class="mt-2 font-body text-red-700">{joinError}</p>{/if}
			{:else if !mayAdd}
				<p class="mt-4 font-body">{m.collection_listener_note()}</p>
			{/if}

			{#if $selectedGroup.map_picture}
				<a href={resolve(`groups/${groupId}/map`)} class="btn mt-4 inline-block">
					🗺 {m.map_title()}
				</a>
			{/if}

			<TagPictures pictures={$selectedGroup.tag_pictures ?? []} {groupId} />
		</header>

		<Parts {parts} chosen={part} address={resolve(`groups/${groupId}`)} />

		{#if part === 'care'}
			<div class="tools font-body">
				{#if $currentUser}
					<MembersPanel
						group={$selectedGroup}
						meId={$currentUser.id}
						{canManage}
						onchange={(g: Group) => void membersChanged(g)}
						onleave={() => void goto(resolve('groups'))}
					/>
				{/if}
				{#if mayAdd}
					<FillTable {groupId} onstored={loadMedia} />
					<p><a href={resolve(`groups/${groupId}/choose`)}>{m.choose_title()}</a></p>
					<ActivityList {groupId} />
				{/if}
				<ActivityPanel
					title={m.activity_title()}
					sources={[
						{ label: m.activity_recordings(), load: () => stats.groupMedia(groupId) },
						{ label: m.activity_notes(), load: () => stats.groupNotes(groupId) }
					]}
				/>
				{#if canManage}
					<CollectionPanel group={$selectedGroup} onchange={(g: Group) => selectedGroup.set(g)} />
					{#if !$selectedGroup.map_picture}
						<p class="my-4">
							<a href={resolve(`groups/${groupId}/map`)}>{m.map_title()}</a>
						</p>
					{/if}
					<MarkPanel group={$selectedGroup} onchange={(g: Group) => selectedGroup.set(g)} />
					<SyncPanel {groupId} onnew={loadMedia} />
				{/if}
				{#if mayAdd}<BinPanel {groupId} onrestored={loadMedia} />{/if}
			</div>
		{:else if part === 'things'}
			<ThingsPart {groupId} mayAdd={isMember && mayAdd} />
		{:else if part === 'to-do'}
			<ToDoList {groupId} mayAdd={isMember && mayAdd} />
		{:else}
			{#if $groupMediaList.length === 0}
				<p class="py-12 text-center font-body text-sm text-gray-400">{m.collection_empty()}</p>
			{:else if filteredRecordings.length === 0}
				<p class="py-12 text-center font-body text-sm text-gray-400">{m.collection_none()}</p>
			{:else}
				<ul class="mb-6">
					{#each filteredRecordings as recording (recording.uuid)}
						<RecordingRow
							{recording}
							place={false}
							href={resolve(`groups/${groupId}/media/${recording.uuid}`)}
						/>
					{/each}
				</ul>

				{#if loadMoreError}
					<div class="mt-6 text-center">
						<button
							class="font-body text-sm text-red-600 underline-offset-2 hover:underline"
							onclick={retryLoadMore}
						>
							{loadMoreError}
						</button>
					</div>
				{:else if hasMore}
					<div class="mt-6 text-center">
						<button onclick={() => void loadMore()} disabled={loadingMore} class="btn">
							{loadingMore ? m.activity_loading() : m.search_more()}
						</button>
					</div>
				{/if}
			{/if}
			<div class="tools large-hides mb-6 mt-8">
				<Drawer title={m.drawer_find_here()}>
					<SearchSort
						bind:sortedRecordings
						bind:filteredRecordings
						{groupId}
						bind:sortOrder={order}
						onorder={orderChanged}
					/>

					<YearsPanel {groupId} />
					<SpeakersPanel {groupId} />
					<TagsPanel
						{groupId}
						{canManage}
						pictures={$selectedGroup.tag_pictures ?? []}
						onchange={(g: Group) => selectedGroup.set(g)}
					/>
				</Drawer>
				{#if $currentUser !== null || $selectedGroup.is_public}
					<Drawer title={m.drawer_take()} bind:open={takeOpen}>
						{#if $currentUser}<KeepPanel {groupId} open={takeOpen} />{/if}
						{#if isMember}
							<TakeOut {groupId} />
							<p class="my-4">
								<a href={resolve(`groups/${groupId}/labels`)} class="underline">
									{m.labels_title()}
								</a>
							</p>
						{/if}
						{#if $selectedGroup.is_public}
							<p class="my-4">
								<a href={resolve(`groups/${groupId}/screen`)} class="underline">
									{m.screen_title()}
								</a>
							</p>
							<details class="my-4">
								<summary class="cursor-pointer underline">{m.podcast_title()}</summary>
								<p class="my-2">{m.podcast_note()}</p>
								<CopyText text={podcastAddress(groupId)} label={m.podcast_title()} />
							</details>
							<details class="my-4">
								<summary class="cursor-pointer underline">{m.oai_title()}</summary>
								<p class="my-2">{m.oai_note({ set: `collection-${groupId}` })}</p>
								<CopyText text={harvestAddress()} label={m.oai_title()} />
							</details>
						{/if}
					</Drawer>
				{/if}
			</div>
		{/if}
	{/if}
</div>

{#if showUploadModal}
	<UploadMediaModal bind:showUploadModal />
{/if}
