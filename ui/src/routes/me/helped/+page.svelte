<script lang="ts">
	import { onMount } from 'svelte';
	import { resolve } from '$app/paths';
	import { numbers } from '#lib/api.ts';
	import NumbersCard from '#lib/components/NumbersCard.svelte';
	import * as m from '#lib/i18n/messages.js';
	import { askNumbers, byNeed, numbersAddress } from '#lib/numbers.ts';
	import type { Helped } from '#lib/numbers.ts';
	import { dateLocale } from '#lib/stores.ts';

	let all = $state<Helped[]>([]);
	let loaded = $state(false);
	let link = $state('');
	let problem = $state('');
	let busy = $state(false);

	const answered = $derived(all.flatMap((one) => (one.numbers ? [one.numbers] : [])));
	const sum = (of: 'recordings' | 'new_recordings'): string =>
		answered.reduce((total, one) => total + one[of], 0).toLocaleString($dateLocale);
	const nameOf = (one: Helped): string => one.numbers?.name ?? new URL(one.link).host;

	/** Each archive shows as soon as it answers: a slow one stops nobody. */
	function ask(one: { id: number; link: string }): void {
		void askNumbers(one.link).then((said) => {
			all = all.map((old) => (old.id === one.id ? { ...old, numbers: said } : old));
		});
	}

	onMount(async () => {
		try {
			const mine = (await numbers.helped()).data;
			all = mine.map((one) => ({ ...one, numbers: undefined }));
			mine.forEach(ask);
			loaded = true;
		} catch {
			problem = m.members_error();
		}
	});

	async function add(event: SubmitEvent): Promise<void> {
		event.preventDefault();
		problem = '';
		if (numbersAddress(link) === null) {
			problem = m.nums_no_link();
			return;
		}
		busy = true;
		try {
			const one = (await numbers.help(link.trim())).data;
			if (!all.some(({ id }) => id === one.id)) all = [...all, { ...one, numbers: undefined }];
			ask(one);
			link = '';
		} catch {
			problem = m.members_error();
		} finally {
			busy = false;
		}
	}

	async function remove(one: Helped): Promise<void> {
		problem = '';
		try {
			await numbers.stopHelp(one.id);
			all = all.filter(({ id }) => id !== one.id);
		} catch {
			problem = m.members_error();
		}
	}
</script>

<svelte:head><title>{m.nums_helped()}</title></svelte:head>

<div class="mx-auto max-w-3xl px-4 py-8 font-body">
	<a href={resolve('me')} class="underline">← {m.nav_me()}</a>
	<h1 class="mt-3 text-3xl font-bold">{m.nums_helped()}</h1>

	{#if answered.length > 1}
		<p class="mt-2 text-lg">
			{m.nums_together({
				archives: String(all.length),
				recordings: sum('recordings'),
				fresh: sum('new_recordings')
			})}
		</p>
	{/if}

	<ul class="mt-5 grid gap-4 sm:grid-cols-2">
		{#each byNeed(all) as one (one.id)}
			<li class="card flex flex-col p-5">
				<h2 class="mb-2 break-words text-xl font-semibold">
					<a href={new URL(one.link).origin} rel="noreferrer" class="hover:underline">
						{nameOf(one)}
					</a>
				</h2>
				{#if one.numbers}
					<NumbersCard numbers={one.numbers} />
				{:else if one.numbers === null}
					<p class="text-red-700">⚠ {m.nums_silent()}</p>
				{:else}
					<p role="status">{m.activity_loading()}</p>
				{/if}
				<button
					onclick={() => void remove(one)}
					class="mt-auto self-start pt-4 text-left text-sm text-gray-600 underline"
				>
					{m.nums_remove({ name: nameOf(one) })}
				</button>
			</li>
		{/each}
	</ul>

	{#if loaded}
		<form onsubmit={add} class="card mt-6 p-5">
			<p class="mb-3">{m.nums_helped_how()}</p>
			<label class="block">
				{m.nums_link()}
				<input
					bind:value={link}
					inputmode="url"
					required
					placeholder="https://…/numbers/…"
					class="field mt-1 block w-full"
				/>
			</label>
			<button disabled={busy} class="btn btn-main mt-3">{m.nums_add()}</button>
		</form>
	{/if}
	{#if problem}<p role="alert" class="mt-3 text-red-700">{problem}</p>{/if}
</div>
