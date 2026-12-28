<script lang="ts">
	import { resolve } from '$app/paths';
	import { currentUser } from '#lib/stores.ts';
	import * as m from '#lib/i18n/messages.js';
	import { chooseLanguage, language, LANGUAGES, languages, unchecked } from '#lib/language.ts';
</script>

<nav
	class="mx-auto mb-4 flex max-w-6xl flex-wrap items-center gap-2 font-body"
	aria-label={m.language_label()}
>
	{#each languages as tag (tag)}
		<button
			lang={tag}
			class={['btn', tag === $language && 'border-gray-900 font-bold']}
			aria-pressed={tag === $language}
			onclick={() => chooseLanguage(tag)}
		>
			{LANGUAGES[tag]}
		</button>
	{/each}
	{#if unchecked($language)}<p class="w-full text-sm text-gray-600">
			{m.language_unchecked()}
			{#if $currentUser}
				<a href={resolve('settings/words')} class="underline">{m.own_title()}</a>
			{/if}
		</p>{/if}
</nav>
