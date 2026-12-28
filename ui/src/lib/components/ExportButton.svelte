<script lang="ts">
	import { resolve } from '$app/paths';
	import { importexport } from '#lib/api.ts';
	import type { ExportKind } from '#lib/api.ts';
	import * as m from '#lib/i18n/messages.js';

	interface Props {
		kind: ExportKind;
		id?: string | number;
		label?: string;
		class?: string;
		/** The page shows the request itself, so do not say where to find it */
		onasked?: () => void;
	}
	const { kind, id, label, class: look = '', onasked }: Props = $props();

	let status = $state<'idle' | 'asking' | 'asked' | 'failed'>('idle');

	async function ask(): Promise<void> {
		status = 'asking';
		try {
			await importexport.requestExport(kind, id);
			status = onasked ? 'idle' : 'asked';
			onasked?.();
		} catch {
			status = 'failed';
		}
	}
</script>

{#if status === 'asked'}
	<p role="status" class="font-body text-sm">
		{m.export_asked()}

		<a href={resolve('settings#files')} class="underline">{m.export_where()}</a>
	</p>
{:else}
	<button class={look} disabled={status === 'asking'} onclick={() => void ask()}>
		{label ?? m.export_button()}
	</button>
	{#if status === 'failed'}<p role="alert" class="font-body text-sm text-red-700">
			{m.export_failed()}
		</p>{/if}
{/if}
