<script lang="ts">
	import { onDestroy } from 'svelte';
	import { codeReader, secretIn } from '#lib/card.ts';
	import * as m from '#lib/i18n/messages.js';
	import { problemOf } from '#lib/recorder.ts';

	const { onsecret }: { onsecret: (secret: string) => void } = $props();

	const reader = codeReader();
	let stream = $state.raw<MediaStream | null>(null);
	let view = $state<HTMLVideoElement | null>(null);
	let problem = $state('');
	let gone = false;

	function close(): void {
		stream?.getTracks().forEach((t) => t.stop());
		stream = null;
	}
	onDestroy(() => {
		gone = true;
		close();
	});

	async function open(): Promise<void> {
		problem = '';
		try {
			stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: 'environment' } });
		} catch (err) {
			problem = problemOf(err) === 'not_allowed' ? m.record_not_allowed() : m.record_no_device();
			return;
		}
		if (gone) return close();
		while (stream && !gone) {
			await new Promise((r) => setTimeout(r, 250));
			if (!view || view.readyState < 2) continue;
			const found = await reader?.detect(view).catch(() => []);
			const secret = found?.map((f) => secretIn(f.rawValue)).find(Boolean);
			if (secret) {
				close();
				onsecret(secret);
			}
		}
	}
</script>

{#if !reader}
	<p class="text-center text-sm text-gray-700">{m.card_other_app()}</p>
{:else if stream}
	<video bind:this={view} srcObject={stream} autoplay muted playsinline class="w-full bg-black"
	></video>
	<p role="status" class="mt-2 text-center">{m.card_hold()}</p>
	<button type="button" class="mt-1 w-full py-2 underline" onclick={close}>
		{m.members_cancel()}
	</button>
{:else}
	<button
		type="button"
		class="w-full rounded-card border border-line px-4 py-4 text-lg"
		onclick={() => void open()}
	>
		{m.card_show()}
	</button>
{/if}
{#if problem}<p role="alert" class="mt-2 text-red-700">{problem}</p>{/if}
