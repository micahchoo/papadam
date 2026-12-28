<script lang="ts">
	import { onMount } from 'svelte';
	import {
		connection,
		onOutboxChange,
		sendWaiting,
		SYNC_TAG,
		throwAway,
		waitingThings,
		waitsForWifi
	} from '#lib/outbox.ts';
	import type { Waiting } from '#lib/outbox.ts';
	import { dateLocale } from '#lib/stores.ts';
	import * as m from '#lib/i18n/messages.js';

	const EVERY = 60_000;

	let things = $state<Waiting[]>([]);
	let sending = $state(false);
	/** The person asked, and it did not work */
	let away = $state(false);
	let asking = $state<string | null>(null);
	let forWifi = $state(false);

	async function look(): Promise<void> {
		things = await waitingThings();
		forWifi = things.some((w) => w.kind === 'recording') && (await waitsForWifi());
		if (things.length === 0) return;
		// The browser then sends also when papadam is closed; not in every browser
		const worker = (await navigator.serviceWorker?.getRegistration()) as
			(ServiceWorkerRegistration & { sync?: { register(tag: string): Promise<void> } }) | undefined;
		await worker?.sync?.register(SYNC_TAG).catch(() => undefined);
	}

	async function send(asked: boolean): Promise<void> {
		if (sending || things.length === 0) return;
		sending = true;
		away = false;
		try {
			await sendWaiting(asked);
		} catch {
			away = asked;
		}
		await look();
		sending = false;
	}

	onMount(() => {
		void look().then(() => send(false));
		const forget = onOutboxChange(() => void look());
		const online = () => void send(false);
		window.addEventListener('online', online);
		connection()?.addEventListener('change', online);
		const timer = setInterval(online, EVERY);
		return () => {
			forget();
			clearInterval(timer);
			window.removeEventListener('online', online);
			connection()?.removeEventListener('change', online);
		};
	});

	const title = (w: Waiting): string =>
		`${w.kind === 'recording' ? m.outbox_recording() : m.outbox_note()}${w.name ? `: ${w.name.replace(/<[^>]*>/g, ' ').trim()}` : ''}`;
	const button = 'border border-gray-900 bg-white px-4 py-2 disabled:opacity-50';
</script>

{#if things.length > 0}
	<details class="border-b-2 border-gray-900 bg-amber-100 px-4 py-3 font-body text-gray-900">
		<summary class="mx-auto max-w-6xl cursor-pointer font-bold">
			<span role="status">
				{sending ? m.outbox_sending() : m.outbox_title({ count: String(things.length) })}
			</span>
		</summary>
		<div class="mx-auto max-w-6xl">
			{#if forWifi}<p class="mt-2 font-bold">{m.outbox_wifi()}</p>{/if}
			<p class="mt-2">{m.outbox_safe()}</p>
			<ul class="my-3 divide-y divide-gray-400 border-y border-gray-400">
				{#each things as thing (thing.id)}
					<li class="flex flex-wrap items-center justify-between gap-x-4 gap-y-2 py-2">
						<span class="min-w-0 break-words">
							{title(thing)}
							<small class="block">
								{new Date(thing.at).toLocaleString($dateLocale, {
									dateStyle: 'medium',
									timeStyle: 'short'
								})}
							</small>
							{#if thing.refused}<span class="block text-red-800">{m.outbox_refused()}</span>{/if}
						</span>
						{#if asking === thing.id}
							<span class="flex flex-wrap items-center gap-2" role="alert">
								{m.outbox_throw_sure()}
								<button class={button} onclick={() => void throwAway(thing.id).then(look)}>
									{m.outbox_throw_yes()}
								</button>
								<button class={button} onclick={() => (asking = null)}>
									{m.outbox_throw_no()}
								</button>
							</span>
						{:else}
							<button class="px-2 py-2 underline" onclick={() => (asking = thing.id)}>
								{m.outbox_throw()}
							</button>
						{/if}
					</li>
				{/each}
			</ul>
			<button class={button} disabled={sending} onclick={() => void send(true)}>
				{sending ? m.outbox_sending() : m.outbox_send()}
			</button>
			{#if away}<p role="alert" class="mt-2">{m.outbox_away()}</p>{/if}
		</div>
	</details>
{/if}
