<script lang="ts">
	import { asks } from '#lib/api.ts';
	import type { AskRequest } from '#lib/api.ts';
	import * as m from '#lib/i18n/messages.js';

	const { request, ondone }: { request: AskRequest; ondone: () => void } = $props();

	let busy = $state(false);
	let failed = $state(false);

	async function answer(said: 'no' | 'listener' | 'contributor'): Promise<void> {
		busy = true;
		failed = false;
		try {
			await asks.answer(request.id, said);
			ondone();
		} catch {
			failed = true;
		} finally {
			busy = false;
		}
	}
</script>

<section class="mt-4 border-2 border-gray-900 p-4">
	<h2 class="font-heading text-xl font-bold">
		{m.ask_wants({ name: request.who, collection: request.group_name })}
	</h2>
	{#if request.full_name}<p class="mt-1">{request.full_name}</p>{/if}
	{#if request.words}<p class="mt-2 whitespace-pre-line break-words">“{request.words}”</p>{/if}
	{#if request.hello}<audio
			controls
			preload="none"
			src={request.hello}
			aria-label={m.hello_of({ name: request.who })}
			class="mt-2 w-full"
		></audio>{/if}
	{#if failed}<p role="alert" class="mt-2 text-red-700">{m.join_failed()}</p>{/if}
	<div class="mt-3 flex flex-wrap gap-3">
		<button
			disabled={busy}
			class="bg-brand-primary px-5 py-3 text-white disabled:opacity-50"
			onclick={() => void answer('contributor')}
		>
			{m.ask_yes_add()}
		</button>
		<button
			disabled={busy}
			class="border border-gray-900 px-5 py-3 disabled:opacity-50"
			onclick={() => void answer('listener')}
		>
			{m.ask_yes_listen()}
		</button>
		<button
			disabled={busy}
			class="px-5 py-3 text-red-700 underline disabled:opacity-50"
			onclick={() => void answer('no')}
		>
			{m.ask_say_no()}
		</button>
	</div>
</section>
