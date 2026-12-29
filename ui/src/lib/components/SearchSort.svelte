<script lang="ts">
	import { kindName } from '#lib/note-kinds.ts';
	import { annotations as annoApi } from '#lib/api.ts';
	import type { ListOrder, MediaStore, Annotation } from '#lib/api.ts';
	import { resolve } from '$app/paths';
	import * as m from '#lib/i18n/messages.js';
	import { selectedGroupMedia, dateLocale } from '#lib/stores.ts';

	type MediaTypeFilter = 'all' | 'audio' | 'video' | 'image';
	type SearchTarget = 'media' | 'annotations';

	interface Props {
		sortedRecordings?: MediaStore[];
		filteredRecordings?: MediaStore[];
		groupId?: number;
		sortOrder?: ListOrder;
		/** The list has only the pages that were asked for: the page may need others now */
		onorder?: (order: ListOrder) => void;
	}
	let {
		sortedRecordings = $bindable([]),
		filteredRecordings = $bindable([]),
		groupId,
		sortOrder = $bindable('newest'),
		onorder
	}: Props = $props();

	let searchQuery = $state('');
	let searchBy = $state<'name' | 'tags'>('name');
	let mediaTypeFilter = $state<MediaTypeFilter>('all');
	let searchTarget = $state<SearchTarget>('media');

	// Annotation search results
	let annoResults = $state<Annotation[]>([]);
	let annoLoading = $state(false);
	let annoError = $state<string | null>(null);
	let searchTimeout: ReturnType<typeof setTimeout> | null = null;
	let asked = 0;

	const sorted = $derived(
		[...$selectedGroupMedia].sort((a, b) => {
			if (sortOrder === 'newest')
				return new Date(b.created_at).getTime() - new Date(a.created_at).getTime();
			if (sortOrder === 'oldest')
				return new Date(a.created_at).getTime() - new Date(b.created_at).getTime();
			if (sortOrder === 'ascending') return a.name.localeCompare(b.name);
			return b.name.localeCompare(a.name);
		})
	);

	const filtered = $derived(
		sorted.filter((r) => {
			// file_extension holds a MIME type, for example audio/mpeg
			if (mediaTypeFilter !== 'all' && !r.file_extension.startsWith(`${mediaTypeFilter}/`)) {
				return false;
			}
			if (searchBy === 'name') return r.name.toLowerCase().includes(searchQuery.toLowerCase());
			const searchTags = searchQuery
				.split(',')
				.map((t) => t.trim().toLowerCase())
				.filter(Boolean);
			return searchTags.every((st) => r.tags.some((t) => t.name.toLowerCase().includes(st)));
		})
	);

	$effect(() => {
		sortedRecordings = sorted;
	});
	$effect(() => {
		filteredRecordings = filtered;
	});

	function handleTargetSwitch(target: SearchTarget): void {
		searchTarget = target;
		if (target === 'annotations' && searchQuery.trim()) {
			void searchAnnotations();
		} else {
			annoResults = [];
		}
	}

	function handleAnnoSearchInput(): void {
		if (searchTarget !== 'annotations') return;
		if (searchTimeout) clearTimeout(searchTimeout);
		searchTimeout = setTimeout(() => {
			void searchAnnotations();
		}, 400);
	}

	async function searchAnnotations(): Promise<void> {
		const turn = ++asked;
		if (!searchQuery.trim()) {
			annoResults = [];
			annoLoading = false;
			return;
		}
		annoLoading = true;
		annoError = null;
		try {
			const params: Parameters<typeof annoApi.list>[0] = {
				search: searchQuery.trim()
			};
			if (groupId !== undefined) params.group = groupId;
			const { data } = await annoApi.list(params);
			// A slow answer to an earlier search must not replace a newer one
			if (turn === asked) annoResults = data.results;
		} catch {
			if (turn === asked) annoError = m.search_failed();
		} finally {
			if (turn === asked) annoLoading = false;
		}
	}

	function typeBadgeClass(t: string): string {
		switch (t) {
			case 'text':
				return 'bg-gray-100 text-gray-700';
			case 'image':
				return 'bg-amber-50 text-amber-700';
			case 'audio':
				return 'bg-emerald-50 text-emerald-700';
			case 'video':
				return 'bg-indigo-50 text-indigo-700';
			case 'media_ref':
				return 'bg-purple-50 text-purple-700';
			default:
				return 'bg-gray-100 text-gray-600';
		}
	}
</script>

<div class="sticky mb-6 w-full flex-1 overflow-y-auto px-3 md:my-6 md:w-3/4">
	<!-- Search target tabs -->
	<div class="mb-3 flex border-b border-line">
		<button
			class="px-4 py-2 font-body text-sm tracking-wide {searchTarget === 'media'
				? 'border-b border-line font-semibold'
				: 'text-gray-500 hover:text-gray-700'}"
			onclick={() => handleTargetSwitch('media')}
		>
			{m.list_recordings()}
		</button>
		<button
			class="px-4 py-2 font-body text-sm tracking-wide {searchTarget === 'annotations'
				? 'border-b border-line font-semibold'
				: 'text-gray-500 hover:text-gray-700'}"
			onclick={() => handleTargetSwitch('annotations')}
		>
			{m.list_notes()}
		</button>
	</div>

	<div class="my-4 flex flex-col gap-4 md:flex-row md:items-center md:justify-between">
		<div class="flex w-full items-center gap-2">
			{#if searchTarget === 'media'}
				<select
					bind:value={searchBy}
					class="shrink-0 border border-line px-2 py-1 font-body text-sm focus:outline-none focus:ring focus:ring-gray-200"
				>
					<option value="name">{m.upload_name()}</option>
					<option value="tags">{m.tags_title()}</option>
				</select>
			{/if}
			<input
				type="text"
				placeholder={searchTarget === 'media' ? m.list_search() : m.list_search_notes()}
				bind:value={searchQuery}
				oninput={handleAnnoSearchInput}
				class="{searchTarget === 'media'
					? 'min-w-0 flex-1'
					: 'w-full'} border border-line px-4 py-2 font-body text-sm focus:outline-none focus:ring focus:ring-gray-200"
			/>
		</div>
		{#if searchTarget === 'media'}
			<div class="flex flex-wrap items-center gap-3">
				<div class="flex items-center">
					<label for="mediaType" class="mr-2 font-body text-xs font-medium text-gray-600">
						{m.list_kind()}
					</label>
					<select
						id="mediaType"
						bind:value={mediaTypeFilter}
						class="border border-line px-2 py-1 font-body text-sm focus:outline-none focus:ring focus:ring-gray-200"
					>
						<option value="all">{m.search_kind_all()}</option>
						<option value="audio">{m.search_kind_audio()}</option>
						<option value="video">{m.search_kind_video()}</option>
						<option value="image">{m.search_kind_image()}</option>
					</select>
				</div>
				<div class="flex items-center">
					<label for="sortOrder" class="mr-2 font-body text-xs font-medium text-gray-600">
						{m.list_order()}
					</label>
					<select
						id="sortOrder"
						bind:value={sortOrder}
						onchange={() => onorder?.(sortOrder)}
						class="border border-line px-2 py-1 font-body text-sm focus:outline-none focus:ring focus:ring-gray-200"
					>
						<option value="newest">{m.list_newest()}</option>
						<option value="oldest">{m.list_oldest()}</option>
						<option value="ascending">{m.list_name_up()}</option>
						<option value="descending">{m.list_name_down()}</option>
					</select>
				</div>
			</div>
		{/if}
	</div>

	{#if searchTarget === 'media' && searchQuery.trim() && groupId !== undefined}
		<p class="mb-4 font-body text-sm">
			<a
				class="underline"
				href={resolve(`search?q=${encodeURIComponent(searchQuery.trim())}&in=${groupId}`)}
			>
				{m.search_whole_collection()}
			</a>
		</p>
	{/if}

	<!-- Annotation search results (shown when Annotations tab active) -->
	{#if searchTarget === 'annotations'}
		{#if annoLoading}
			<p class="py-4 text-center font-body text-sm text-gray-500">{m.search_loading()}</p>
		{:else if annoError}
			<p class="py-4 text-center font-body text-sm text-red-700">{annoError}</p>
		{:else if annoResults.length > 0}
			<div class="divide-y divide-gray-200">
				{#each annoResults as anno}
					<div class="py-3">
						<div class="flex items-start gap-2">
							<span
								class="shrink-0 px-1.5 py-0.5 font-body text-xs {typeBadgeClass(
									anno.annotation_type
								)}"
							>
								{kindName(anno.annotation_type)}
							</span>
							<p class="line-clamp-2 font-body text-sm text-gray-800">
								{anno.annotation_text || '(no text)'}
							</p>
						</div>
						<div class="mt-1 flex items-center gap-2">
							<a
								href={resolve(`groups/${anno.group}/media/${anno.media_reference_id}`)}
								class="font-body text-xs text-gray-600 underline-offset-2 hover:underline"
							>
								{m.list_open_recording()}
							</a>
							<span class="font-body text-xs text-gray-400">
								{new Date(anno.created_at).toLocaleDateString($dateLocale, {
									day: 'numeric',
									month: 'short',
									year: 'numeric'
								})}
							</span>
						</div>
					</div>
				{/each}
			</div>
		{:else if searchQuery.trim()}
			<p class="py-4 text-center font-body text-sm text-gray-400">{m.list_no_notes()}</p>
		{/if}
	{/if}
</div>
