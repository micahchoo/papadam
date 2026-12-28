<script lang="ts">
	import { onDestroy, onMount } from 'svelte';
	import { page } from '$app/state';
	import { guests, isAxiosError } from '#lib/api.ts';
	import Recorder from '#lib/components/Recorder.svelte';
	import * as m from '#lib/i18n/messages.js';
	import { canRecord } from '#lib/recorder.ts';

	const token = $derived(page.params['token'] ?? '');

	let status = $state<'loading' | 'open' | 'ended' | 'offline' | 'sent' | 'undone'>('loading');
	let name = $state('');
	let who = $state('');
	let about = $state('');
	let file = $state.raw<File | null>(null);
	let heard = $state('');
	let busy = $state(false);
	let failed = $state(false);
	let undo = '';

	const ended = (err: unknown): boolean => isAxiosError(err) && err.response?.status === 404;

	async function load(): Promise<void> {
		try {
			name = (await guests.open(token)).data.group_name;
			status = 'open';
		} catch (err) {
			status = ended(err) ? 'ended' : 'offline';
		}
	}
	onMount(load);

	function take(chosen: File | null): void {
		if (heard) URL.revokeObjectURL(heard);
		file = chosen;
		heard = chosen ? URL.createObjectURL(chosen) : '';
		failed = false;
	}
	onDestroy(() => take(null));

	async function send(e: SubmitEvent): Promise<void> {
		e.preventDefault();
		if (!file) return;
		const form = new FormData();
		form.append('who', who.trim());
		form.append('name', about.trim());
		form.append('upload', file);
		busy = true;
		failed = false;
		try {
			undo = (await guests.send(token, form)).data.undo;
			status = 'sent';
			take(null);
		} catch (err) {
			if (ended(err)) status = 'ended';
			else failed = true;
		} finally {
			busy = false;
		}
	}

	async function takeBack(): Promise<void> {
		busy = true;
		failed = false;
		try {
			await guests.undo(undo);
			status = 'undone';
		} catch {
			failed = true;
		} finally {
			busy = false;
		}
	}
</script>

<svelte:head><title>{name || m.guest_button()}</title></svelte:head>

<div class="mx-auto max-w-md px-4 py-10 font-body text-lg">
	{#if status === 'loading'}
		<p>{m.activity_loading()}</p>
	{:else if status === 'offline'}
		<p role="alert">
			{m.login_offline()}
			<button class="underline" onclick={() => void load()}>{m.activity_again()}</button>
		</p>
	{:else if status === 'ended'}
		<!-- What the person said is still theirs -->
		<p role="alert">{m.guest_ended()}</p>
		{#if heard}<audio controls src={heard} class="mt-4 w-full"></audio>{/if}
	{:else if status === 'undone'}
		<p role="status" class="text-2xl">{m.guest_undone()}</p>
	{:else if status === 'sent'}
		<p role="status" class="font-heading text-3xl font-black">{m.guest_thanks()}</p>
		<button
			disabled={busy}
			class="mt-8 py-2 text-red-700 underline disabled:opacity-50"
			onclick={() => void takeBack()}
		>
			{m.guest_undo()}
		</button>
		{#if failed}<p role="alert" class="mt-2 text-red-700">{m.join_failed()}</p>{/if}
	{:else}
		<p>{m.guest_welcome()}</p>
		<h1 class="mb-6 mt-1 break-words font-heading text-4xl font-black">{name}</h1>
		{#if !file}
			<Recorder onrecorded={take} />
			<label class="block {canRecord() ? 'text-base' : ''}">
				{canRecord() ? m.record_or_file() : m.upload_file()}
				<input
					type="file"
					accept="audio/*,video/*"
					class="mt-1 block w-full"
					onchange={(e: Event) => take((e.currentTarget as HTMLInputElement).files?.[0] ?? null)}
				/>
			</label>
		{:else}
			{#if file.type.startsWith('video/')}
				<!-- svelte-ignore a11y_media_has_caption -->
				<video controls playsinline src={heard} class="w-full bg-black"></video>
			{:else}<audio controls src={heard} class="w-full"></audio>{/if}
			<button type="button" disabled={busy} class="py-2 underline" onclick={() => take(null)}>
				{m.guest_again()}
			</button>
			<form class="mt-4 space-y-4" onsubmit={(e: SubmitEvent) => void send(e)}>
				<label class="block">
					{m.guest_who()}
					<input
						required
						bind:value={who}
						maxlength="200"
						autocomplete="name"
						class="mt-1 block w-full border border-gray-400 bg-white px-3 py-3"
					/>
				</label>
				<label class="block">
					{m.guest_about()}
					<input
						bind:value={about}
						maxlength="300"
						class="mt-1 block w-full border border-gray-400 bg-white px-3 py-3"
					/>
				</label>
				<p class="text-base text-gray-700">{m.guest_who_hears({ name })}</p>
				{#if failed}<p role="alert" class="text-red-700">{m.guest_failed()}</p>{/if}
				<button
					disabled={busy || !who.trim()}
					class="w-full bg-brand-primary px-6 py-4 text-xl text-white disabled:opacity-50"
				>
					{busy ? m.upload_sending() : m.guest_send()}
				</button>
			</form>
		{/if}
	{/if}
</div>
