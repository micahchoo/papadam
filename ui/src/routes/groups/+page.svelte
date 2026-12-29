<script lang="ts">
	import DOMPurify from 'dompurify';
	import { onMount } from 'svelte';
	import Mark from '#lib/components/Mark.svelte';
	import NewCollection from '#lib/components/NewCollection.svelte';
	import { goto } from '$app/navigation';
	import { auth, groups } from '#lib/api.ts';
	import type { Group, GroupInList } from '#lib/api.ts';
	import { resolve } from '$app/paths';
	import { currentUser, isAuthenticated } from '#lib/stores.ts';
	import * as m from '#lib/i18n/messages.js';

	type View = 'joined' | 'available';

	// A visitor has no collections of their own, so show what there is to hear
	let view = $state<View>($isAuthenticated ? 'joined' : 'available');
	let collections = $state<GroupInList[]>([]);
	let loading = $state(true);
	let error = $state('');
	let hasMore = $state(false);
	let currentPage = $state(1);
	let loadingMore = $state(false);
	let loadMoreError = $state<string | null>(null);
	let joining = $state<number | null>(null);
	let asked = 0;
	let joinFailed = $state<number | null>(null);

	async function load(membership: View): Promise<void> {
		const turn = ++asked;
		loading = true;
		loadingMore = false;
		error = '';
		currentPage = 1;
		loadMoreError = null;
		try {
			const { data } = await groups.list({ membership });
			// A slow answer for the other tab must not replace this one
			if (turn !== asked) return;
			collections = data.results;
			hasMore = data.next !== null;
		} catch {
			if (turn !== asked) return;
			collections = [];
			error = m.collections_load_error();
		} finally {
			if (turn === asked) loading = false;
		}
	}

	onMount(() => void load(view));

	async function switchView(next: View): Promise<void> {
		if (next === view) return;
		view = next;
		await load(next);
	}

	async function loadMore(): Promise<void> {
		const turn = ++asked;
		loadingMore = true;
		loadMoreError = null;
		try {
			currentPage += 1;
			const { data } = await groups.list({ page: currentPage, membership: view });
			if (turn !== asked) return;
			collections = [...collections, ...data.results];
			hasMore = data.next !== null;
		} catch {
			if (turn !== asked) return;
			currentPage -= 1;
			loadMoreError = m.collections_load_more_error();
		} finally {
			if (turn === asked) loadingMore = false;
		}
	}

	function retryLoadMore(): void {
		loadMoreError = null;
		void loadMore();
	}

	/** The maker is its keeper: load the new right, then go there */
	async function opened(made: Group): Promise<void> {
		currentUser.set((await auth.me()).data);
		await goto(resolve(`groups/${made.id}`));
	}

	async function join(id: number): Promise<void> {
		joining = id;
		joinFailed = null;
		try {
			await groups.join(id);
			currentUser.set((await auth.me()).data);
			await goto(resolve(`groups/${id}`));
		} catch {
			joinFailed = id;
		} finally {
			joining = null;
		}
	}
</script>

<div class="relative mx-auto max-w-5xl px-4 py-6">
	<div class="mx-auto mb-6 flex max-w-5xl flex-wrap items-center justify-between gap-4">
		<h1 class="font-heading text-3xl font-bold tracking-tight">
			{view === 'joined' ? m.collections_tab_mine() : m.collections_tab_discover()}
		</h1>
		{#if $isAuthenticated}
			<div class="inline-flex rounded-full bg-gray-200 p-1" role="tablist">
				<button
					role="tab"
					aria-selected={view === 'joined'}
					class="min-h-10 rounded-full px-4 font-body {view === 'joined'
						? 'bg-surface font-semibold shadow-sm'
						: 'text-gray-700'}"
					onclick={() => void switchView('joined')}
				>
					{m.collections_tab_mine()}
				</button>
				<button
					role="tab"
					aria-selected={view === 'available'}
					class="min-h-10 rounded-full px-4 font-body {view === 'available'
						? 'bg-surface font-semibold shadow-sm'
						: 'text-gray-700'}"
					onclick={() => void switchView('available')}
				>
					{m.collections_tab_discover()}
				</button>
			</div>
		{/if}
	</div>
	{#if error}
		<p class="font-body text-red-700">{error}</p>
	{:else if loading}
		<div class="flex min-h-[40vh] items-center justify-center">
			<div class="loader h-12 w-12 rounded-full border-4 border-t-4 border-line ease-linear"></div>
		</div>
	{:else if collections.length === 0}
		<p class="font-body text-gray-500">
			{view === 'joined' ? m.collections_empty_mine() : m.collections_empty_discover()}
		</p>
	{:else}
		<div class="mx-auto grid max-w-5xl grid-cols-2 gap-3 sm:gap-4 md:grid-cols-3">
			{#each collections as collection (collection.id)}
				<article class="card flex flex-col overflow-hidden">
					<a href={resolve(`groups/${collection.id}`)} class="block flex-1">
						<Mark group={collection} class="aspect-[3/2] w-full" />
						<div class="p-3 sm:p-4">
							<h2 class="break-words text-lg font-bold">{collection.name}</h2>
							<!-- eslint-disable-next-line svelte/no-at-html-tags -->
							<p class="mt-1 line-clamp-2 font-body text-gray-600">
								{@html DOMPurify.sanitize(collection.description)}
							</p>
							<p class="mt-2 font-body text-sm text-gray-600">
								{m.collections_recordings_count({ count: String(collection.media_count ?? 0) })}
								&middot;
								{m.collections_people_count({ count: String(collection.users_count ?? 0) })}
							</p>
						</div>
					</a>
					{#if view === 'available'}
						<div class="px-3 pb-4 sm:px-4">
							{#if joinFailed === collection.id}
								<p role="alert" class="mb-2 font-body text-sm text-red-700">
									{m.collections_join_error()}
								</p>
							{/if}
							{#if $isAuthenticated}
								<button
									onclick={() => void join(collection.id)}
									disabled={joining !== null}
									aria-label="{m.collections_join()}: {collection.name}"
									class="btn btn-main"
								>
									{joining === collection.id ? m.collections_joining() : m.collections_join()}
								</button>
							{:else}
								<a href={resolve('auth/login')} class="font-body underline">
									{m.collections_login_to_join()}
								</a>
							{/if}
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
				<button onclick={() => void loadMore()} disabled={loadingMore} class="btn">
					{loadingMore ? m.collections_loading_more() : m.collections_load_more()}
				</button>
			</div>
		{/if}
	{/if}
	{#if $isAuthenticated}
		<NewCollection onmade={(made: Group) => void opened(made)} />
	{/if}
</div>

<style>
	.loader {
		border-top-color: var(--brand-accent);
		animation: spinner 0.6s linear infinite;
	}
	@keyframes spinner {
		0% {
			transform: rotate(0deg);
		}
		100% {
			transform: rotate(360deg);
		}
	}
</style>
