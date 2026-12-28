<script lang="ts">
	import { things } from '#lib/api.ts';
	import type { Thing, ThingKind } from '#lib/api.ts';
	import DraftFile from '#lib/components/DraftFile.svelte';
	import * as m from '#lib/i18n/messages.js';
	import { THING_KINDS } from '#lib/thing-kinds.ts';

	/** Makes a thing, or changes the one that is given */
	const {
		groupId,
		thing,
		first = 'word',
		onsaved,
		oncancel
	}: {
		groupId: number;
		thing?: Thing;
		first?: ThingKind;
		onsaved: (thing: Thing) => void;
		oncancel: () => void;
	} = $props();

	// The form opens fresh each time, so the first values are the right ones
	// svelte-ignore state_referenced_locally
	let kind = $state<ThingKind>(thing?.kind ?? first);
	// svelte-ignore state_referenced_locally
	let name = $state(thing?.name ?? '');
	// svelte-ignore state_referenced_locally
	let text = $state(thing?.text ?? '');
	// svelte-ignore state_referenced_locally
	let isPublic = $state(thing?.is_public ?? true);
	let picture = $state<File | '' | undefined>();
	let voice = $state<File | '' | undefined>();
	let busy = $state(false);
	let failed = $state(false);

	async function save(e: SubmitEvent): Promise<void> {
		e.preventDefault();
		busy = true;
		failed = false;
		const fields = {
			kind,
			name: name.trim(),
			text: text.trim(),
			is_public: isPublic,
			picture,
			voice
		};
		try {
			const { data } = thing
				? await things.change(thing.uuid, fields)
				: await things.create(groupId, fields);
			onsaved(data);
		} catch {
			failed = true;
		} finally {
			busy = false;
		}
	}
</script>

<form class="card my-4 p-5 font-body" onsubmit={(e: SubmitEvent) => void save(e)}>
	{#if !thing}
		<div class="mb-4 flex flex-wrap gap-2" role="radiogroup" aria-label={m.thing_add()}>
			{#each Object.entries(THING_KINDS) as [value, words] (value)}
				<label class={['btn cursor-pointer', kind === value && 'border-gray-900 font-bold']}>
					<input type="radio" bind:group={kind} {value} class="h-5 w-5" />
					{words.one()}
				</label>
			{/each}
		</div>
	{/if}
	<label class="mb-4 block">
		{THING_KINDS[kind].one()}
		<input bind:value={name} required maxlength="200" class="field mt-1 block w-full" />
	</label>
	<DraftFile kind="voice" label={THING_KINDS[kind].voice()} old={thing?.voice} bind:value={voice} />
	<label class="mb-4 block">
		{THING_KINDS[kind].text()}
		<textarea
			bind:value={text}
			maxlength="5000"
			rows={kind === 'recipe' ? 5 : 2}
			class="field mt-1 block w-full"></textarea>
	</label>
	<DraftFile kind="photo" label={m.photo_add()} old={thing?.picture} bind:value={picture} />
	<label class="mb-4 flex items-center gap-3">
		<input type="checkbox" bind:checked={isPublic} class="h-5 w-5" />
		{m.media_public()}
	</label>
	{#if failed}<p role="alert" class="mb-3 text-red-700">{m.set_not_saved()}</p>{/if}
	<div class="flex flex-wrap gap-3">
		<button class="btn btn-main" disabled={busy || !name.trim()}>
			{busy ? m.edit_saving() : m.edit_save()}
		</button>
		<button type="button" class="btn" onclick={oncancel}>{m.members_cancel()}</button>
	</div>
</form>
