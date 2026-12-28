<script lang="ts">
	import { resolve } from '$app/paths';
	import * as m from '#lib/i18n/messages.js';
	import { onMount } from 'svelte';
	import { goto } from '$app/navigation';
	import { exhibits } from '#lib/api.ts';
	import type { Exhibit } from '#lib/api.ts';
	import axios from 'axios';
	import {
		canChange,
		isAuthenticated,
		selectedGroup,
		exhibitEnabled,
		dateLocale
	} from '#lib/stores.ts';

	let exhibitList = $state<Exhibit[]>([]);
	let loading = $state(true);
	let error = $state('');
	let loadMoreError = $state<string | null>(null);
	let hasMore = $state(false);
	let currentPage = $state(1);
	let loadingMore = $state(false);

	let showCreate = $state(false);
	let newTitle = $state('');
	let newDescription = $state('');
	let newIsPublic = $state(true);
	let creating = $state(false);
	let createError = $state('');

	onMount(async () => {
		if (!$exhibitEnabled) {
			await goto(resolve(''));
			return;
		}
		try {
			const { data } = await exhibits.list();
			exhibitList = data.results;
			hasMore = data.next !== null;
		} catch {
			error = m.exhibits_failed();
		} finally {
			loading = false;
		}
	});

	async function loadMore(): Promise<void> {
		loadingMore = true;
		loadMoreError = null;
		try {
			currentPage += 1;
			const { data } = await exhibits.list({ page: currentPage });
			exhibitList = [...exhibitList, ...data.results];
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

	async function handleCreate() {
		if (!newTitle.trim()) {
			createError = m.edit_missing_name();
			return;
		}
		if (!$selectedGroup) {
			createError = m.exhibits_need_collection();
			return;
		}
		creating = true;
		createError = '';
		try {
			const { data } = await exhibits.create({
				title: newTitle.trim(),
				description: newDescription.trim(),
				is_public: newIsPublic,
				group: $selectedGroup.id
			});
			exhibitList = [data, ...exhibitList];
			showCreate = false;
			newTitle = '';
			newDescription = '';
			newIsPublic = true;
		} catch (err: unknown) {
			if (axios.isAxiosError(err) && err.response?.data) {
				const data = err.response.data as Record<string, string[] | string>;
				const detail = typeof data['detail'] === 'string' ? data['detail'] : null;
				createError = detail ?? m.exhibits_not_made();
			} else {
				createError = m.exhibits_not_made();
			}
		} finally {
			creating = false;
		}
	}
</script>

<div class="mx-auto max-w-5xl px-4 py-6">
	<!-- Masthead -->
	<header class="mb-6">
		<div class="flex items-baseline justify-between">
			<h1 class="text-3xl font-bold tracking-tight">{m.exhibits_title()}</h1>
			{#if $isAuthenticated}
				<button
					onclick={() => {
						showCreate = !showCreate;
					}}
					class="btn"
				>
					{showCreate ? m.exhibits_cancel() : m.exhibits_new()}
				</button>
			{/if}
		</div>
	</header>

	{#if showCreate}
		<div class="card mb-8 p-6">
			<h2 class="mb-4 font-heading text-xl font-bold">{m.exhibits_new()}</h2>
			{#if createError}
				<p class="mb-3 border border-red-300 bg-red-50 px-3 py-2 font-body text-sm text-red-700">
					{createError}
				</p>
			{/if}

			<label class="mb-1 block font-body text-sm font-medium text-gray-600" for="ex-title">
				{m.upload_name()}
			</label>
			<input id="ex-title" type="text" bind:value={newTitle} class="field mb-4 w-full" />

			<label class="mb-1 block font-body text-sm font-medium text-gray-600" for="ex-desc">
				{m.upload_description()}
			</label>
			<textarea id="ex-desc" bind:value={newDescription} rows="3" class="field mb-4 w-full"
			></textarea>

			<label class="mb-4 flex items-center gap-2 font-body text-sm text-gray-600">
				<input type="checkbox" bind:checked={newIsPublic} />
				{m.exhibits_everyone()}
			</label>

			<button onclick={() => void handleCreate()} disabled={creating} class="btn btn-main">
				{creating ? m.edit_saving() : m.exhibits_create()}
			</button>
		</div>
	{/if}

	{#if error}
		<p class="font-body text-red-700">{error}</p>
	{:else if loading}
		<p class="py-12 text-center font-body text-sm text-gray-500">{m.exhibits_loading()}</p>
	{:else if exhibitList.length === 0}
		<p class="py-12 text-center font-body text-sm text-gray-400">{m.exhibits_empty()}</p>
	{:else}
		<!-- Magazine-style feature spread -->
		<div class="grid grid-cols-1 gap-4 md:grid-cols-2">
			{#each exhibitList as exhibit, i}
				<article class={['card p-5', i === 0 && 'md:col-span-2']}>
					<div class="flex items-start justify-between">
						<div>
							<h2
								class={[
									'font-heading font-bold leading-tight text-gray-900',
									i === 0 ? 'text-3xl' : 'text-xl'
								]}
							>
								<a href={resolve(`exhibits/${exhibit.uuid}`)} class="hover:underline">
									{exhibit.title}
								</a>
							</h2>
							{#if exhibit.description}
								<p
									class={[
										'mt-2 font-body leading-relaxed text-gray-600',
										i === 0 ? 'text-base' : 'line-clamp-3 text-sm'
									]}
								>
									{exhibit.description}
								</p>
							{/if}
							<p class="mt-2 font-body text-sm text-gray-600">
								{m.exhibits_parts({ count: String(exhibit.blocks.length) })}
								<span class="mx-1">&middot;</span>
								{exhibit.is_public ? m.exhibit_public() : m.exhibit_private()}
								<span class="mx-1">&middot;</span>
								{new Date(exhibit.created_at).toLocaleDateString($dateLocale, {
									day: 'numeric',
									month: 'short',
									year: 'numeric'
								})}
							</p>
						</div>
						<div class="ml-4 flex shrink-0 gap-3">
							<a
								href={resolve(`exhibits/${exhibit.uuid}`)}
								class="font-body text-sm text-gray-600 underline-offset-2 hover:underline"
							>
								{m.exhibits_view()}
							</a>
							{#if $canChange(exhibit.group ?? -1, exhibit.created_by)}
								<a
									href={resolve(`exhibits/${exhibit.uuid}/edit`)}
									class="font-body text-sm text-gray-500 underline-offset-2 hover:underline"
								>
									{m.exhibits_edit()}
								</a>
							{/if}
						</div>
					</div>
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
					{loadingMore ? m.activity_loading() : m.search_more()}
				</button>
			</div>
		{/if}
	{/if}
</div>
