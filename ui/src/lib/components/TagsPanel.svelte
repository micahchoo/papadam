<script lang="ts">
	import { resolve } from '$app/paths';
	import { groups } from '#lib/api.ts';
	import JoinTags from '#lib/components/JoinTags.svelte';
	import TagPictureChoice from '#lib/components/TagPictureChoice.svelte';
	import type { Group, TagGraph, TagPicture } from '#lib/api.ts';
	import * as m from '#lib/i18n/messages.js';

	interface Props {
		groupId: number;
		canManage?: boolean;
		pictures?: TagPicture[];
		onchange?: (group: Group) => void;
	}
	const { groupId, canManage = false, pictures = [], onchange = () => undefined }: Props = $props();

	let graph = $state<TagGraph | null>(null);
	let failed = $state(false);
	let chosen = $state<number | null>(null);

	const top = $derived(Math.max(1, ...(graph?.nodes.map((n) => n.value) ?? [])));
	const tag = $derived(graph?.nodes.find((n) => n.id === chosen));
	const together = $derived.by(() => {
		const partners = new Map(
			graph?.links
				.filter((l) => l.source === chosen || l.target === chosen)
				.map((l) => [l.source === chosen ? l.target : l.source, l.value])
		);
		return (graph?.nodes ?? [])
			.filter((n) => partners.has(n.id))
			.map((n) => ({ ...n, value: partners.get(n.id) ?? 0 }))
			.sort((a, b) => b.value - a.value);
	});

	async function load(): Promise<void> {
		failed = false;
		try {
			graph = (await groups.tagGraph(groupId)).data;
		} catch {
			failed = true;
		}
	}

	/** A tag that is gone can also be on the page around: its picture, the recordings */
	async function joined(): Promise<void> {
		chosen = null;
		await load();
		await groups.get(groupId).then(
			(r) => onchange(r.data),
			() => undefined
		);
	}

	const searchFor = (name: string): string =>
		resolve(`search?${new URLSearchParams({ q: name, in: String(groupId) }).toString()}`);
</script>

{#snippet chip(n: { id: number; name: string; value: number }, size: number)}
	<button
		class="border px-3 py-1.5 {n.id === chosen
			? 'border-gray-900 bg-gray-900 text-white'
			: 'border-gray-400 hover:bg-gray-100'}"
		style:font-size="{size}rem"
		aria-pressed={n.id === chosen}
		onclick={() => (chosen = n.id === chosen ? null : n.id)}
	>
		{n.name} <span class="text-sm opacity-70">{n.value}</span>
	</button>
{/snippet}

<details
	class="mt-4 font-body"
	ontoggle={(e: Event) => {
		if ((e.currentTarget as HTMLDetailsElement).open && !graph) void load();
	}}
>
	<summary class="cursor-pointer">{m.tags_title()}</summary>
	{#if failed}
		<p role="alert" class="mt-3 text-red-700">
			{m.tags_failed()}
			<button class="underline" onclick={() => void load()}>{m.activity_again()}</button>
		</p>
	{:else if !graph}
		<p class="mt-3 text-gray-600">{m.activity_loading()}</p>
	{:else if graph.nodes.length === 0}
		<p class="mt-3 text-gray-600">{m.tags_none()}</p>
	{:else}
		{#if canManage && graph.nodes.length > 1}
			<JoinTags {groupId} tags={graph.nodes} onjoined={joined} />{/if}
		<div class="mt-3 flex flex-wrap items-center gap-2">
			{#each graph.nodes as n (n.id)}
				{@render chip(n, 0.9 + (0.6 * n.value) / top)}
			{/each}
		</div>
		{#if tag}
			<div class="mt-4 border-l-4 border-gray-900 pl-4" aria-live="polite">
				<a href={searchFor(tag.name)} class="text-lg font-bold underline">
					{m.tags_show({ tag: tag.name })}
				</a>
				{#if canManage}
					<TagPictureChoice
						{groupId}
						{tag}
						chosen={pictures.find((p) => p.id === tag.id)?.picture ?? ''}
						{onchange}
					/>
				{/if}
				{#if together.length > 0}
					<p class="mt-3">{m.tags_together()}</p>
					<div class="mt-2 flex flex-wrap gap-2">
						{#each together as n (n.id)}{@render chip(n, 1)}{/each}
					</div>
				{/if}
			</div>
		{/if}
	{/if}
</details>
