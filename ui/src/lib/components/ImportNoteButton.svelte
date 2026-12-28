<script lang="ts">
	import { resolve } from '$app/paths';
	import { importexport } from '#lib/api.ts';
	import * as m from '#lib/i18n/messages.js';

	const { recordingUuid }: { recordingUuid: string } = $props();

	let status = $state<'idle' | 'sending' | 'sent' | 'failed'>('idle');

	async function send(event: Event): Promise<void> {
		const input = event.currentTarget as HTMLInputElement;
		const file = input.files?.[0];
		if (!file) return;
		status = 'sending';
		try {
			await importexport.requestImport(file, {
				type: 'annotation',
				import_for_media: recordingUuid
			});
			status = 'sent';
		} catch {
			status = 'failed';
			input.value = ''; // else choosing the same file again does nothing
		}
	}
</script>

{#if status === 'sent'}
	<p role="status" class="px-4 py-2 font-body text-sm">
		{m.import_note_sent()}

		<a href={resolve('settings#files')} class="underline">{m.export_where()}</a>
	</p>
{:else}
	<label
		class="block cursor-pointer px-4 py-2 font-body text-sm focus-within:outline hover:bg-gray-50"
	>
		{status === 'sending' ? m.import_sending() : m.import_note()}
		<input
			type="file"
			accept=".tar"
			class="sr-only"
			disabled={status === 'sending'}
			onchange={(e: Event) => void send(e)}
		/>
	</label>
	{#if status === 'failed'}<p role="alert" class="px-4 pb-2 font-body text-sm text-red-700">
			{m.import_failed()}
		</p>{/if}
{/if}
