<script lang="ts">
	import { onMount } from 'svelte';
	import { resolve } from '$app/paths';
	import { asks, news, noteChanges, takeBack } from '#lib/api.ts';
	import type { AskRequest, News, NewsItem, NoteChange, TakeBackRequest } from '#lib/api.ts';
	import AskAnswer from '#lib/components/AskAnswer.svelte';
	import TakeBackAnswer from '#lib/components/TakeBackAnswer.svelte';
	import NoteChangeAnswer from '#lib/components/NoteChangeAnswer.svelte';
	import { plainWords } from '#lib/plain-words.ts';
	import { kindName } from '#lib/note-kinds.ts';
	import { waiting } from '#lib/news.ts';
	import { dateLocale } from '#lib/stores.ts';
	import * as m from '#lib/i18n/messages.js';

	let list = $state<News | null>(null);
	let asked = $state<TakeBackRequest[]>([]);
	let changes = $state<NoteChange[]>([]);
	let wanting = $state<AskRequest[]>([]);
	let decided = $state<NoteChange[]>([]);
	let failed = $state(false);
	const toAnswer = $derived(
		asked.length +
			wanting.length +
			(list?.guests.length ?? 0) +
			changes.length +
			(typeof list?.disk_free === 'number' ? 1 : 0)
	);

	async function load(): Promise<void> {
		failed = false;
		try {
			const [seen, requests, proposed, people] = await Promise.all([
				news.get(),
				takeBack.list(),
				noteChanges.list(),
				asks.list()
			]);
			wanting = people.data;
			list = seen.data;
			asked = requests.data;
			changes = proposed.data.waiting;
			decided = proposed.data.decided;
			waiting.set(toAnswer);
			if (list.new) void news.seen(list.at).catch(() => waiting.set(toAnswer + (list?.new ?? 0)));
		} catch {
			failed = true;
		}
	}
	onMount(load);

	function answered(uuid: string): void {
		asked = asked.filter((a) => a.uuid !== uuid);
		changes = changes.filter((c) => c.uuid !== uuid);
		waiting.set(toAnswer);
	}

	const day = (at: string): string =>
		new Date(at).toLocaleDateString($dateLocale, {
			day: 'numeric',
			month: 'short',
			year: 'numeric'
		});
</script>

<svelte:head><title>{m.news_title()}</title></svelte:head>

<div class="mx-auto max-w-2xl px-4 py-6 font-body">
	<h1 class="font-heading text-3xl font-black tracking-tight">{m.news_title()}</h1>
	<p class="mt-3">
		<a href={resolve('search?favourite=1')} class="underline">★ {m.favourite_title()}</a>
	</p>
	{#if failed}
		<p role="alert" class="mt-4 text-red-700">
			{m.news_failed()}
			<button class="underline" onclick={() => void load()}>{m.activity_again()}</button>
		</p>
	{:else if !list}
		<p class="mt-4 text-gray-600">{m.activity_loading()}</p>
	{:else}
		{#if typeof list.disk_free === 'number'}
			<p role="alert" class="mt-4 border-l-4 border-red-700 pl-3">
				{m.news_disk({ percent: String(list.disk_free) })}

				<a class="underline" href={resolve('settings#health')}>{m.news_disk_see()}</a>
			</p>
		{/if}
		{#each wanting as request (request.id)}
			<AskAnswer
				{request}
				ondone={() => {
					wanting = wanting.filter((w) => w.id !== request.id);
					waiting.set(toAnswer);
				}}
			/>
		{/each}
		{#each list.guests as guest (guest.uuid)}
			<a
				href={resolve(`groups/${guest.group}/media/${guest.uuid}`)}
				class="mt-4 block border-2 border-gray-900 p-4 hover:bg-gray-100"
			>
				<span class="font-heading text-xl font-bold">{m.guest_news({ name: guest.who })}</span>
				<span class="block">{guest.name}</span>
				<span class="block text-sm text-gray-600">{m.guest_news_note()}</span>
			</a>
		{/each}
		{#each asked as request (request.uuid)}
			<TakeBackAnswer {request} ondone={() => answered(request.uuid)} />
		{/each}
		{#each changes as change (change.uuid)}
			<NoteChangeAnswer {change} ondone={() => answered(change.uuid)} />
		{/each}
		{#if list.questions.length}
			<h2 class="mt-6 font-heading text-xl font-bold">{m.question_list()}</h2>
			<ul class="mt-2">
				{#each list.questions as item (item.uuid)}{@render note(item)}{/each}
			</ul>
		{/if}
		{#each decided as change (change.uuid)}
			<p class="mt-4 border-l-4 border-gray-400 pl-3">
				{change.decision === 'accepted' ? m.correct_accepted() : m.correct_declined()}

				<a class="underline" href={resolve(`groups/${change.group}/media/${change.recording}`)}>
					{change.recording_name}
				</a>: “{change.text.slice(0, 120)}”
			</p>
		{/each}
		{#if list.items.length === 0 && toAnswer === 0 && list.questions.length === 0 && decided.length === 0}
			<p class="mt-4">{m.news_none()}</p>
		{/if}
		<ul class="mt-4">
			{#each list.items as item (item.uuid)}
				{@render note(item)}
			{/each}
		</ul>
	{/if}
</div>

{#snippet note(item: NewsItem)}
	<li class="border-t border-gray-200">
		<a
			href={resolve(`groups/${item.group}/media/${item.recording}`)}
			class="block border-l-4 py-3 pl-3 hover:bg-gray-100 {item.is_new
				? 'border-brand-primary'
				: 'border-transparent'}"
		>
			{#if item.is_new}<span class="mr-1 bg-brand-primary px-2 py-0.5 text-sm text-white">
					{m.news_new()}
				</span>{/if}
			<span class="font-bold">{item.who || m.news_someone()}</span>
			{list?.questions.includes(item)
				? m.question_asks()
				: item.is_reply
					? m.news_replied()
					: m.news_noted()}
			<span class="block font-heading text-lg">{item.recording_name}</span>
			<span class="block text-sm text-gray-600">
				{kindName(item.kind)} · {day(item.created_at)}{#if plainWords(item.text)}{' · '}{plainWords(
						item.text
					).slice(0, 120)}{/if}
			</span>
		</a>
	</li>
{/snippet}
