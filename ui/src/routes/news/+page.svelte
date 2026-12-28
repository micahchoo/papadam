<script lang="ts">
	import { onMount } from 'svelte';
	import { base } from '$app/paths';
	import { news, takeBack } from '$lib/api';
	import type { News, TakeBackRequest } from '$lib/api';
	import TakeBackAnswer from '$lib/components/TakeBackAnswer.svelte';
	import { kindName } from '$lib/note-kinds';
	import { waiting } from '$lib/news';
	import { dateLocale } from '$lib/stores';
	import * as m from '$lib/i18n/messages';

	let list = $state<News | null>(null);
	let asked = $state<TakeBackRequest[]>([]);
	let failed = $state(false);

	async function load(): Promise<void> {
		failed = false;
		try {
			const [seen, requests] = await Promise.all([news.get(), takeBack.list()]);
			list = seen.data;
			asked = requests.data;
			waiting.set(asked.length);
			if (list.new) void news.seen(list.at).catch(() => waiting.set(asked.length + (list?.new ?? 0)));
		} catch {
			failed = true;
		}
	}
	onMount(load);

	function answered(uuid: string): void {
		asked = asked.filter((a) => a.uuid !== uuid);
		waiting.set(asked.length);
	}

	/** The words of a note can hold markup */
	const words = (html: string): string => new DOMParser().parseFromString(html, 'text/html').body.textContent ?? '';
	const day = (at: string): string => new Date(at).toLocaleDateString($dateLocale, { day: 'numeric', month: 'short', year: 'numeric' });
</script>

<svelte:head><title>{m.news_title()}</title></svelte:head>

<div class="mx-auto max-w-2xl px-4 py-6 font-body">
	<h1 class="font-heading text-3xl font-black tracking-tight">{m.news_title()}</h1>
	<p class="mt-3"><a href="{base}/search?favourite=1" class="underline">★ {m.favourite_title()}</a></p>
	{#if failed}
		<p role="alert" class="mt-4 text-red-700">{m.news_failed()} <button class="underline" onclick={() => void load()}>{m.activity_again()}</button></p>
	{:else if !list}
		<p class="mt-4 text-gray-600">{m.activity_loading()}</p>
	{:else}
		{#each asked as request (request.uuid)}
			<TakeBackAnswer {request} ondone={() => answered(request.uuid)} />
		{/each}
		{#if list.items.length === 0 && asked.length === 0}
			<p class="mt-4">{m.news_none()}</p>
		{/if}
		<ul class="mt-4">
			{#each list.items as item (item.uuid)}
				<li class="border-t border-gray-200">
					<a
						href="{base}/groups/{item.group}/media/{item.recording}"
						class="block border-l-4 py-3 pl-3 hover:bg-gray-100 {item.is_new ? 'border-brand-primary' : 'border-transparent'}"
					>
						{#if item.is_new}<span class="mr-1 bg-brand-primary px-2 py-0.5 text-sm text-white">{m.news_new()}</span>{/if}
						<span class="font-bold">{item.who || m.news_someone()}</span>
						{item.is_reply ? m.news_replied() : m.news_noted()}
						<span class="block font-heading text-lg">{item.recording_name}</span>
						<span class="block text-sm text-gray-600">
							{kindName(item.kind)} · {day(item.created_at)}{#if words(item.text)}{' · '}{words(item.text).slice(0, 120)}{/if}
						</span>
					</a>
				</li>
			{/each}
		</ul>
	{/if}
</div>
