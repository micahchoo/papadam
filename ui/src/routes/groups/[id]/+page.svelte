<script lang="ts">
	import SyncPanel from '#lib/components/SyncPanel.svelte';
	import CopyText from '#lib/components/CopyText.svelte';
	import { harvestAddress, podcastAddress } from '#lib/api.ts';
	import DOMPurify from 'dompurify';
	import { onMount } from 'svelte';
	import { goto } from '$app/navigation';
	import { resolve } from '$app/paths';
	import { page } from '$app/state';
	import { auth, groups, isAxiosError, stats } from '#lib/api.ts';
	import type { Group, MediaStore } from '#lib/api.ts';
	import { selectedGroup, groupMediaList, dateLocale, canAdd, currentUser } from '#lib/stores.ts';

	import { allRecordings, recordingsPage } from '#lib/keep.ts';
	import { playInRow } from '#lib/queue.ts';
	import * as m from '#lib/i18n/messages.js';
	import KeepPanel from '#lib/components/KeepPanel.svelte';
	import ActivityList from '#lib/components/ActivityList.svelte';
	import ActivityPanel from '#lib/components/ActivityPanel.svelte';
	import Mark from '#lib/components/Mark.svelte';
	import MarkPanel from '#lib/components/MarkPanel.svelte';
	import AskToJoin from '#lib/components/AskToJoin.svelte';
	import BinPanel from '#lib/components/BinPanel.svelte';
	import Cover from '#lib/components/Cover.svelte';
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
	let showUploadModal = $state(false);
	let sortedRecordings = $state<MediaStore[]>([]);
	let filteredRecordings = $state<MediaStore[]>([]);
	let hasMore = $state(false);
	let currentPage = $state(1);
	let loadingMore = $state(false);
	let loadMoreError = $state<string | null>(null);

	let joining = $state(false);
	let joinError = $state('');

	const isMember = $derived($selectedGroup?.users.some((u) => u.id === $currentUser?.id) ?? false);
	const keepers = $derived($selectedGroup?.users.filter((u) => u.role === 'keeper') ?? []);
	const canManage = $derived(
		keepers.some((u) => u.id === $currentUser?.id) ||
			(($currentUser?.is_superuser ?? false) && keepers.length === 0)
	);

	/** Show the new list of people, and give this person the rights of their new role. */
	async function membersChanged(group: Group): Promise<void> {
		selectedGroup.set(group);
		currentUser.set((await auth.me()).data);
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

	/** The first page, from the start */
	async function loadMedia(): Promise<void> {
		const { data } = await recordingsPage(groupId);
		groupMediaList.set(data.results);
		hasMore = data.next !== null;
		currentPage = 1;
	}

	onMount(async () => {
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
		try {
			currentPage += 1;
			const { data } = await recordingsPage(groupId, currentPage);
			groupMediaList.update((list) => [...list, ...data.results]);
			hasMore = data.next !== null;
		} catch {
			currentPage -= 1;
			loadMoreError = m.collections_load_more_error();
		} finally {
			loadingMore = false;
		}
	}

	function retryLoadMore(): void {
		loadMoreError = null;
		void loadMore();
	}
</script>

<div class="mx-auto max-w-6xl px-4 py-6">
	{#if isPrivate}
		<AskToJoin {groupId} />
	{:else if error}
		<p class="text-red-700">{error}</p>
	{:else if loading}
		<p class="text-gray-500">{m.activity_loading()}</p>
	{:else if $selectedGroup}
		<!-- Masthead-style collection header -->
		<header class="mb-6 border-b-2 border-gray-900 pb-4">
			<div class="flex items-center gap-4">
				<Mark group={$selectedGroup} class="h-16 w-16 shrink-0" />
				<h1 class="min-w-0 break-words font-heading text-4xl font-black tracking-tight">
					{$selectedGroup.name}
				</h1>
			</div>
			<p class="mt-2 max-w-2xl font-body text-gray-600">
				{@html DOMPurify.sanitize($selectedGroup.description)}
			</p>
			{#if !$currentUser}
				<p class="mt-4 font-body">
					{m.collection_visitor_note()}
					<a href={resolve('auth/login')} class="underline">{m.collections_login_to_join()}</a>
				</p>
			{:else if !isMember}
				<div class="mt-4 flex flex-wrap items-center gap-3 font-body">
					<button
						onclick={() => void join()}
						disabled={joining}
						class="bg-brand-primary px-6 py-2.5 text-white hover:opacity-90 disabled:opacity-50"
					>
						{joining ? m.collections_joining() : m.collections_join()}
					</button>
					<span>{m.collection_visitor_note()}</span>
				</div>
				{#if joinError}<p role="alert" class="mt-2 font-body text-red-700">{joinError}</p>{/if}
			{:else}
				<div class="mt-4 flex flex-wrap items-center gap-3">
					{#if $canAdd($selectedGroup.id)}
						<button
							class="border border-gray-900 px-5 py-2 font-body text-sm font-medium tracking-wide hover:bg-gray-900 hover:text-white"
							onclick={() => (showUploadModal = true)}
						>
							{m.upload_title()}
						</button>
					{:else}
						<p class="font-body">{m.collection_listener_note()}</p>
					{/if}
				</div>
			{/if}

			{#if $selectedGroup.map_picture}
				<a
					href={resolve(`groups/${groupId}/map`)}
					class="mt-4 inline-block border border-gray-900 px-5 py-3 font-body"
				>
					🗺 {m.map_title()}
				</a>
			{/if}

			<TagPictures pictures={$selectedGroup.tag_pictures ?? []} {groupId} />

			{#if $groupMediaList.length > 1}
				<button
					class="mt-4 border border-gray-900 px-5 py-3 font-body disabled:opacity-50"
					disabled={gathering}
					onclick={() => void playAll()}
				>
					▶ {m.queue_play_all()}
				</button>
				{#if playAllFailed}<p role="alert" class="mt-1 font-body text-red-700">
						{m.queue_failed()}
					</p>{/if}
			{/if}
			<details class="large-hides mt-4 font-body">
				<summary class="cursor-pointer py-2">{m.collection_more()}</summary>
				<div class="border-l-2 border-gray-300 pl-4">
					{#if $currentUser && (isMember || canManage)}
						<MembersPanel
							group={$selectedGroup}
							meId={$currentUser.id}
							{canManage}
							onchange={(g: Group) => void membersChanged(g)}
							onleave={() => void goto(resolve('groups'))}
						/>
						<ActivityPanel
							title={m.activity_title()}
							sources={[
								{ label: m.activity_recordings(), load: () => stats.groupMedia(groupId) },
								{ label: m.activity_notes(), load: () => stats.groupNotes(groupId) }
							]}
						/>
					{/if}

					{#if canManage && !$selectedGroup.map_picture}
						<p class="my-4 font-body">
							<a href={resolve(`groups/${groupId}/map`)} class="underline">{m.map_title()}</a>
						</p>
					{/if}

					{#if canManage}
						<MarkPanel group={$selectedGroup} onchange={(g: Group) => selectedGroup.set(g)} />
					{/if}

					{#if canManage}
						<SyncPanel {groupId} onnew={loadMedia} />
					{/if}

					{#if canManage || $canAdd($selectedGroup.id)}
						<ActivityList {groupId} />
					{/if}

					{#if $currentUser}
						<KeepPanel {groupId} />
					{/if}

					{#if isMember}
						<TakeOut {groupId} />
						<p class="my-4 font-body">
							<a href={resolve(`groups/${groupId}/labels`)} class="underline">
								{m.labels_title()}
							</a>
						</p>
					{/if}
					{#if $selectedGroup.is_public}
						<p class="my-4 font-body">
							<a href={resolve(`groups/${groupId}/screen`)} class="underline">
								{m.screen_title()}
							</a>
						</p>
						<details class="my-4 font-body">
							<summary class="cursor-pointer underline">{m.podcast_title()}</summary>
							<p class="my-2">{m.podcast_note()}</p>
							<CopyText text={podcastAddress(groupId)} label={m.podcast_title()} />
						</details>
						<details class="large-hides my-4 font-body">
							<summary class="cursor-pointer underline">{m.oai_title()}</summary>
							<p class="my-2">{m.oai_note({ set: `collection-${groupId}` })}</p>
							<CopyText text={harvestAddress()} label={m.oai_title()} />
						</details>
					{/if}

					{#if $canAdd($selectedGroup.id)}
						<FillTable {groupId} onstored={loadMedia} />
					{/if}

					<YearsPanel {groupId} />
					<SpeakersPanel {groupId} />

					<TagsPanel
						{groupId}
						{canManage}
						pictures={$selectedGroup.tag_pictures ?? []}
						onchange={(g: Group) => selectedGroup.set(g)}
					/>

					{#if $canAdd($selectedGroup.id)}
						<BinPanel {groupId} onrestored={loadMedia} />
					{/if}
				</div>
			</details>
		</header>

		<SearchSort bind:sortedRecordings bind:filteredRecordings {groupId} />

		{#if $groupMediaList.length === 0}
			<p class="py-12 text-center font-body text-sm text-gray-400">{m.collection_empty()}</p>
		{:else if filteredRecordings.length === 0}
			<p class="py-12 text-center font-body text-sm text-gray-400">{m.collection_none()}</p>
		{:else}
			<!-- Newspaper column grid -->
			<div class="mt-6 grid grid-cols-1 gap-x-8 gap-y-10 md:grid-cols-2 lg:grid-cols-3">
				{#each filteredRecordings as recording, i}
					<article class={['group border-t border-gray-300 pt-4', i === 0 && 'md:col-span-2']}>
						<a href={resolve(`groups/${groupId}/media/${recording.uuid}`)} class="block">
							<Cover src={recording.cover} class="mb-3 aspect-video w-full" />
							<h2
								class={[
									'font-heading font-bold leading-tight text-gray-900 group-hover:underline',
									i === 0 ? 'text-2xl' : 'text-lg'
								]}
							>
								{recording.name}
							</h2>
						</a>
						<p class="mt-1 font-body text-xs text-gray-500">
							{recording.speaker || (recording.created_by?.username ?? m.person_unknown())}
							<span class="mx-1">&middot;</span>
							{new Date(recording.created_at).toLocaleDateString($dateLocale, {
								day: 'numeric',
								month: 'short',
								year: 'numeric'
							})}
						</p>
						{#if recording.description}
							<p
								class={[
									'mt-2 font-body text-sm leading-relaxed text-gray-700',
									i === 0 ? 'line-clamp-4' : 'line-clamp-3'
								]}
							>
								{recording.description}
							</p>
						{/if}
						{#if recording.tags.length > 0}
							<div class="mt-2 flex flex-wrap gap-1">
								{#each recording.tags.slice(0, 4) as tag}
									{#if tag.name && tag.count > 0 && tag.name.length <= 30}
										<span class="font-body text-xs uppercase tracking-wider text-gray-500">
											{tag.name}
										</span>
									{/if}
								{/each}
							</div>
						{/if}
					</article>
				{/each}
			</div>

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
					<button
						onclick={() => void loadMore()}
						disabled={loadingMore}
						class="border border-gray-900 px-6 py-2 font-body text-sm tracking-wide hover:bg-gray-900 hover:text-white disabled:opacity-50"
					>
						{loadingMore ? m.activity_loading() : m.search_more()}
					</button>
				</div>
			{/if}
		{/if}
	{/if}
</div>

{#if showUploadModal}
	<UploadMediaModal bind:showUploadModal />
{/if}
