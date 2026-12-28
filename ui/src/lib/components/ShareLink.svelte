<script lang="ts">
	import { shareAddress } from '#lib/api.ts';
	import type { ShareKind } from '#lib/api.ts';
	import * as m from '#lib/i18n/messages.js';

	/** Only for something public: others would get a page that says "not found" */
	const { kind, uuid, name }: { kind: ShareKind; uuid: string; name: string } = $props();

	const href = $derived(
		`https://wa.me/?text=${encodeURIComponent(`${name}\n${shareAddress(kind, uuid)}`)}`
	);
</script>

<a
	{href}
	target="_blank"
	rel="noopener noreferrer"
	class="inline-block border border-gray-900 px-4 py-2 font-body text-sm hover:bg-gray-900 hover:text-white"
>
	{m.share_whatsapp()}
</a>
