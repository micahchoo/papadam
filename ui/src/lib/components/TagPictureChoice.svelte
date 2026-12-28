<script lang="ts">
	import { groups } from '$lib/api';
	import type { Group } from '$lib/api';
	import * as m from '$lib/i18n/messages';

	interface Props {
		groupId: number;
		tag: { id: number; name: string };
		chosen: string;
		onchange: (group: Group) => void;
	}
	const { groupId, tag, chosen, onchange }: Props = $props();

	/** Old phones know all of these (Emoji 5 of 2017, or before) */
	const PICTURES = [
		'🥁', '🎵', '🎤', '💃', '🎭', '📖', '🌿', '🌾', '🌳', '🌧️', '💧', '☀️', '🐄', '🐦', '🐟', '🐘',
		'🍲', '🍚', '🏠', '🙏', '🕌', '⛪', '🕯️', '🎉', '💍', '👶', '👵', '👩', '👨', '👧', '✊',
		'🏫', '🏥', '💊', '👕', '🏺', '🔨', '🚜', '🛒', '🚌', '⚖️', '🗳️', '❤️'
	];

	let busy = $state(false);
	let failed = $state(false);

	async function choose(picture: string): Promise<void> {
		busy = true;
		failed = false;
		try {
			onchange((await groups.setTagPicture(groupId, tag.id, picture)).data);
		} catch {
			failed = true;
		} finally {
			busy = false;
		}
	}
</script>

<fieldset class="mt-4" disabled={busy}>
	<legend>{m.tag_picture_choose({ tag: tag.name })}</legend>
	<div class="mt-2 flex flex-wrap gap-1">
		{#each PICTURES as p (p)}
			<button
				class="h-11 w-11 border text-2xl {p === chosen ? 'border-gray-900 bg-gray-200' : 'border-transparent hover:border-gray-400'}"
				aria-pressed={p === chosen}
				onclick={() => void choose(p === chosen ? '' : p)}>{p}</button
			>
		{/each}
	</div>
	<p class="mt-1 text-sm text-gray-600">{m.tag_picture_note()}</p>
	{#if failed}<p role="alert" class="text-red-700">{m.join_failed()}</p>{/if}
</fieldset>
