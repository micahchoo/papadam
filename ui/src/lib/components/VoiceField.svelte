<script lang="ts">
	import * as m from '#lib/i18n/messages.js';
	import { canAskPhone, canRecord } from '#lib/recorder.ts';
	import Recorder from './Recorder.svelte';

	interface Props {
		/** What the voice is for; also the name of the player */
		label: string;
		url: string | null;
		removeLabel: string;
		/** Both give the new address; empty when there is none */
		save: (file: File) => Promise<string>;
		remove: () => Promise<string>;
		onchange: (url: string) => void;
	}
	const { label, url, removeLabel, save, remove, onchange }: Props = $props();

	let busy = $state(false);
	let failed = $state(false);

	async function run(action: () => Promise<string>): Promise<void> {
		busy = true;
		failed = false;
		try {
			onchange(await action());
		} catch {
			failed = true;
		} finally {
			busy = false;
		}
	}
</script>

{#if url}
	<audio controls preload="none" src={url} aria-label={label} class="mb-3 w-full"></audio>
	<button
		type="button"
		disabled={busy}
		class="mb-3 py-2 text-red-700 underline"
		onclick={() => void run(remove)}
	>
		{removeLabel}
	</button>
{/if}
{#if busy}<p role="status">{m.activity_loading()}</p>
{:else if canRecord() || canAskPhone()}<Recorder
		soundOnly
		onrecorded={(file: File) => void run(() => save(file))}
	/>
{:else}
	<input
		type="file"
		accept="audio/*"
		aria-label={label}
		onchange={(e: Event) => {
			const file = (e.currentTarget as HTMLInputElement).files?.[0];
			if (file) void run(() => save(file));
		}}
	/>
{/if}
{#if failed}<p role="alert" class="mt-2 text-red-700">{m.hello_failed()}</p>{/if}
