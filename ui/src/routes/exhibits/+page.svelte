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

<div class="mx-auto max-w-5xl px-4 py-8">
	<!-- Masthead -->
	<header class="mb-8 border-b-2 border-gray-900 pb-4">
		<div class="flex items-baseline justify-between">
			<h1 class="font-heading text-4xl font-black tracking-tight">{m.exhibits_title()}</h1>
			{#if $isAuthenticated}
				<button
					onclick={() => {
						showCreate = !showCreate;
					}}
					class="border border-gray-900 px-5 py-2 font-body text-sm font-medium tracking-wide hover:bg-gray-900 hover:text-white"
				>
					{showCreate ? m.exhibits_cancel() : m.exhibits_new()}
				</button>
			{/if}
		</div>
	</header>

	{#if showCreate}
		<div class="mb-8 border border-gray-200 p-6">
			<h2 class="mb-4 font-heading text-xl font-bold">{m.exhibits_new()}</h2>
			{#if createError}
				<p class="mb-3 border border-red-300 bg-red-50 px-3 py-2 font-body text-sm text-red-700">
					{createError}
				</p>
			{/if}

			<label class="mb-1 block font-body text-sm font-medium text-gray-600" for="ex-title">
				{m.upload_name()}
			</label>
			<input
				id="ex-title"
				type="text"
				bind:value={newTitle}
				class="mb-4 w-full border border-gray-300 px-3 py-2 font-body text-sm focus:outline-none focus:ring focus:ring-gray-200"
			/>

			<label class="mb-1 block font-body text-sm font-medium text-gray-600" for="ex-desc">
				{m.upload_description()}
			</label>
			<textarea
				id="ex-desc"
				bind:value={newDescription}
				rows="3"
				class="mb-4 w-full border border-gray-300 px-3 py-2 font-body text-sm focus:outline-none focus:ring focus:ring-gray-200"
			></textarea>

			<label class="mb-4 flex items-center gap-2 font-body text-sm text-gray-600">
				<input type="checkbox" bind:checked={newIsPublic} />
				{m.exhibits_everyone()}
			</label>

			<button
				onclick={() => void handleCreate()}
				disabled={creating}
				class="bg-brand-primary px-5 py-2 font-body text-sm text-white hover:opacity-90 disabled:opacity-50"
			>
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
		<div class="grid grid-cols-1 gap-x-8 gap-y-10 md:grid-cols-2">
			{#each exhibitList as exhibit, i}
				<article class={['border-t border-gray-300 pt-4', i === 0 && 'md:col-span-2']}>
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
							<p class="mt-2 font-body text-xs text-gray-400">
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
</div>
