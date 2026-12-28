<script lang="ts">
	import { archive } from '#lib/api.ts';
	import type { FileProof } from '#lib/api.ts';
	import * as m from '#lib/i18n/messages.js';
	import { dateLocale } from '#lib/stores.ts';

	const { uuid }: { uuid: string } = $props();
	let proof = $state<FileProof | null>(null);
	let status = $state<'loading' | 'ready' | 'failed'>('loading');

	const day = (at: string): string =>
		new Date(at).toLocaleDateString($dateLocale, { dateStyle: 'medium' });

	async function load(): Promise<void> {
		status = 'loading';
		try {
			proof = (await archive.proof(uuid)).data.proof;
			status = 'ready';
		} catch {
			status = 'failed';
		}
	}
</script>

<details
	class="my-3 font-body"
	ontoggle={(e: Event) => {
		if ((e.currentTarget as HTMLDetailsElement).open) void load();
	}}
>
	<summary class="cursor-pointer py-1">{m.proof_title()}</summary>
	{#if status === 'loading'}
		<p class="mt-2 text-gray-600">{m.activity_loading()}</p>
	{:else if status === 'failed'}
		<p role="alert" class="mt-2 text-red-700">
			{m.error_load_failed()}
			<button class="underline" onclick={() => void load()}>{m.activity_again()}</button>
		</p>
	{:else if !proof}
		<p class="mt-2">{m.proof_none()}</p>
	{:else if proof.state === 'good'}
		<p class="mt-2">
			✓ {m.proof_good({ since: day(proof.since), checked: day(proof.checked_at) })}
		</p>
	{:else}
		<p class="mt-2 font-bold text-red-700">
			{proof.state === 'missing' ? m.proof_missing() : m.proof_changed({ since: day(proof.since) })}
		</p>
	{/if}
	{#if status === 'ready' && proof?.sha256}
		<p class="mt-2 text-sm text-gray-700">{m.proof_code()}</p>
		<code class="block break-all text-xs">{proof.sha256}</code>
	{/if}
</details>
