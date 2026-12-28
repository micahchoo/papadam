<script lang="ts">
	import * as m from '#lib/i18n/messages.js';
	import { chooseLanguage, language, LANGUAGES, languages, unchecked } from '#lib/language.ts';
</script>

<nav
	class="mx-auto mb-8 flex max-w-6xl flex-wrap items-center gap-2 font-body"
	aria-label={m.language_label()}
>
	{#each languages as tag (tag)}
		<button
			lang={tag}
			class="px-4 py-2 text-base {tag === $language
				? 'bg-white font-bold text-gray-900'
				: 'border border-gray-400 text-white'}"
			aria-pressed={tag === $language}
			onclick={() => chooseLanguage(tag)}
		>
			{LANGUAGES[tag]}
		</button>
	{/each}
	{#if unchecked($language)}<p class="w-full text-sm text-gray-300">
			{m.language_unchecked()}
		</p>{/if}
</nav>
