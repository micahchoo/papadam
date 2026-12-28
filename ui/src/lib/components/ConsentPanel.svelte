<script lang="ts">
	import { archive } from '#lib/api.ts';
	import type { MediaStore } from '#lib/api.ts';
	import Recorder from '#lib/components/Recorder.svelte';
	import { canRecord } from '#lib/recorder.ts';
	import { dateLocale } from '#lib/stores.ts';
	import * as m from '#lib/i18n/messages.js';

	const {
		recording,
		onchange
	}: { recording: MediaStore; onchange: (recording: MediaStore) => void } = $props();

	let busy = $state(false);
	let error = $state('');
	let voice = $state('');
	let removing = $state(false);
	/** Kept when it was not sent: the speaker may be gone already */
	let unsent = $state.raw<File | null>(null);

	async function run(action: () => Promise<void>): Promise<void> {
		busy = true;
		error = '';
		try {
			await action();
		} catch {
			error = m.join_failed();
		} finally {
			busy = false;
			removing = false;
		}
	}

	const keep = (file: File) => {
		unsent = file;
		return run(async () => {
			onchange((await archive.giveConsent(recording.uuid, file)).data);
			unsent = null;
		});
	};

	const hear = () =>
		run(async () => void (voice = (await archive.consent(recording.uuid)).data.url));

	const takeAway = () =>
		run(async () => {
			await archive.removeConsent(recording.uuid);
			voice = '';
			onchange({ ...recording, consent_at: null });
		});
</script>

<section class="mt-4 border border-gray-300 bg-white p-4 font-body">
	{#if recording.consent_at}
		<p class="font-medium">
			✓ {m.consent_given({
				date: new Date(recording.consent_at).toLocaleDateString($dateLocale, {
					dateStyle: 'medium'
				})
			})}
		</p>
		{#if voice}
			<!-- A video also plays here: the voice is what counts -->
			<!-- svelte-ignore a11y_autoplay (only after the person asks to hear it) -->
			<audio controls autoplay src={voice} class="mt-3 w-full"></audio>
		{/if}
		<div class="mt-2 flex flex-wrap gap-3">
			{#if !voice}<button
					disabled={busy}
					class="border border-gray-900 px-4 py-2"
					onclick={() => void hear()}
				>
					{m.consent_hear()}
				</button>{/if}
			{#if removing}
				<button
					disabled={busy}
					class="bg-red-700 px-4 py-2 text-white"
					onclick={() => void takeAway()}
				>
					{m.consent_remove_confirm()}
				</button>
				<button class="px-3 py-2 underline" onclick={() => (removing = false)}>
					{m.members_cancel()}
				</button>
			{:else}
				<button class="px-3 py-2 text-red-700 underline" onclick={() => (removing = true)}>
					{m.members_remove()}
				</button>
			{/if}
		</div>
	{:else if unsent}
		<p>{busy ? m.answer_sending() : m.consent_unsent()}</p>
		{#if !busy}<button
				class="mt-2 border border-gray-900 px-4 py-2"
				onclick={() => {
					if (unsent) void keep(unsent);
				}}
			>
				{m.activity_again()}
			</button>{/if}
	{:else}
		<details>
			<summary class="cursor-pointer">{m.consent_missing()}</summary>
			<p class="mt-3">{m.consent_ask()}</p>
			<p class="mb-3 mt-1 text-xl">“{m.consent_words()}”</p>
			<Recorder onrecorded={(file: File) => void keep(file)} />
			<label class="block text-sm">
				{canRecord() ? m.record_or_file() : m.upload_file()}
				<input
					type="file"
					accept="audio/*,video/*"
					class="mt-1 w-full border border-gray-300 px-3 py-2"
					onchange={(e: Event) => {
						const file = (e.currentTarget as HTMLInputElement).files?.[0];
						if (file) void keep(file);
					}}
				/>
			</label>
		</details>
	{/if}
	{#if error}<p role="alert" class="mt-2 text-red-700">{error}</p>{/if}
</section>
