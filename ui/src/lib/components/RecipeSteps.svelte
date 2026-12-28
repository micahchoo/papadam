<script lang="ts">
	import { things } from '#lib/api.ts';
	import type { Thing } from '#lib/api.ts';
	import DraftFile from '#lib/components/DraftFile.svelte';
	import * as m from '#lib/i18n/messages.js';

	/** For who may change the recipe: add, move and remove its steps */
	const { thing, onchange }: { thing: Thing; onchange: (thing: Thing) => void } = $props();

	let text = $state('');
	let picture = $state<File | '' | undefined>();
	let voice = $state<File | '' | undefined>();
	let busy = $state(false);
	let failed = $state(false);

	async function run(work: () => Promise<{ data: Thing }>): Promise<boolean> {
		busy = true;
		failed = false;
		try {
			onchange((await work()).data);
			return true;
		} catch {
			failed = true;
			return false;
		} finally {
			busy = false;
		}
	}

	async function add(e: SubmitEvent): Promise<void> {
		e.preventDefault();
		const kept = await run(() =>
			things.addStep(thing.uuid, {
				text: text.trim(),
				picture: picture ?? undefined,
				voice: voice ?? undefined
			})
		);
		if (!kept) return;
		text = '';
		picture = voice = undefined;
	}

	const move = (at: number, by: 1 | -1) => {
		const order = thing.steps.map((s) => s.id);
		order.splice(at + by, 0, ...order.splice(at, 1));
		return run(() => things.orderSteps(thing.uuid, order));
	};
	const nameOf = (at: number): string =>
		m.step_number({ number: String(at + 1), count: String(thing.steps.length) });
</script>

<details class="font-body">
	<summary>{m.step_title()}</summary>
	<ol class="mb-4 divide-y divide-line">
		{#each thing.steps as step, at (step.id)}
			<li class="flex items-center gap-2 py-2">
				<span class="min-w-0 flex-1 break-words">
					{at + 1}. {step.text || (step.voice ? '🔊' : '')}
				</span>
				<button
					class="btn px-4"
					disabled={busy || at === 0}
					aria-label={m.exedit_up({ name: nameOf(at) })}
					onclick={() => void move(at, -1)}
				>
					↑
				</button>
				<button
					class="btn px-4"
					disabled={busy || at === thing.steps.length - 1}
					aria-label={m.exedit_down({ name: nameOf(at) })}
					onclick={() => void move(at, 1)}
				>
					↓
				</button>
				<button
					class="btn px-4"
					disabled={busy}
					aria-label={m.words_remove({ text: nameOf(at) })}
					onclick={() => void run(() => things.removeStep(thing.uuid, step.id))}
				>
					✕
				</button>
			</li>
		{/each}
	</ol>
	<form onsubmit={(e: SubmitEvent) => void add(e)}>
		<label class="mb-4 block">
			{m.step_text()}
			<textarea bind:value={text} rows="2" maxlength="2000" class="field mt-1 block w-full"
			></textarea>
		</label>
		{#key thing.steps.length}
			<DraftFile kind="voice" label={m.step_say()} bind:value={voice} />
			<DraftFile kind="photo" label={m.photo_add()} bind:value={picture} />
		{/key}
		{#if failed}<p role="alert" class="mb-3 text-red-700">{m.set_not_saved()}</p>{/if}
		<button class="btn" disabled={busy || !(text.trim() || picture || voice)}>
			{busy ? m.edit_saving() : m.step_add()}
		</button>
	</form>
</details>
