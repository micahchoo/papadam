<script lang="ts">
	import { onMount } from 'svelte';
	import { goto } from '$app/navigation';
	import { resolve } from '$app/paths';
	import { playLists } from '#lib/api.ts';
	import type { ShortList } from '#lib/api.ts';
	import * as m from '#lib/i18n/messages.js';
	import { currentUser } from '#lib/stores.ts';

	let mine = $state<ShortList[]>([]);
	let status = $state<'loading' | 'ready' | 'failed'>('loading');
	let name = $state('');
	let failed = $state(false);

	onMount(async () => {
		try {
			mine = (await playLists.mine()).data;
			status = 'ready';
		} catch {
			status = 'failed';
		}
	});

	async function make(e: SubmitEvent): Promise<void> {
		e.preventDefault();
		failed = false;
		try {
			const { data } = await playLists.create(name.trim());
			await goto(resolve(`lists/${data.uuid}`));
		} catch {
			failed = true;
		}
	}
</script>

<svelte:head><title>{m.lists_title()}</title></svelte:head>

<div class="mx-auto max-w-xl px-4 py-6 font-body">
	<h1>{m.lists_title()}</h1>
	<p class="mt-2">{m.lists_what()}</p>
	{#if !$currentUser}
		<a href={resolve('auth/login?next=/lists')} class="btn mt-4">{m.nav_login()}</a>
	{:else if status === 'loading'}
		<p class="mt-4">{m.activity_loading()}</p>
	{:else if status === 'failed'}
		<p role="alert" class="mt-4 text-red-700">{m.join_failed()}</p>
	{:else}
		{#if mine.length}
			<ul class="card mt-6 px-5">
				{#each mine as list (list.uuid)}
					<li class="border-b border-line last:border-0">
						<a href={resolve(`lists/${list.uuid}`)} class="block py-4 hover:underline">
							<span class="break-words text-lg font-semibold">{list.name}</span>
							<span class="block text-gray-600">
								{m.lists_count({ count: String(list.count) })}
							</span>
						</a>
					</li>
				{/each}
			</ul>
		{/if}
		<form class="mt-6 flex flex-wrap items-end gap-3" onsubmit={(e: SubmitEvent) => void make(e)}>
			<label class="min-w-0 flex-1 basis-48">
				{m.lists_new()}
				<input bind:value={name} required maxlength="120" class="field mt-1 block w-full" />
			</label>
			<button class="btn" disabled={!name.trim()}>{m.edit_save()}</button>
		</form>
		{#if failed}<p role="alert" class="mt-3 text-red-700">{m.join_failed()}</p>{/if}
	{/if}
</div>
