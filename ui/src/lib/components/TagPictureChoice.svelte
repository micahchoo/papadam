<script lang="ts">
	import { groups } from '#lib/api.ts';
	import type { Group } from '#lib/api.ts';
	import PictureGrid from '#lib/components/PictureGrid.svelte';
	import * as m from '#lib/i18n/messages.js';

	interface Props {
		groupId: number;
		tag: { id: number; name: string };
		chosen: string;
		onchange: (group: Group) => void;
	}
	const { groupId, tag, chosen, onchange }: Props = $props();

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
	<PictureGrid {chosen} onchoose={(p: string) => void choose(p)} />
	<p class="mt-1 text-sm text-gray-600">{m.tag_picture_note()}</p>
	{#if failed}<p role="alert" class="text-red-700">{m.join_failed()}</p>{/if}
</fieldset>
