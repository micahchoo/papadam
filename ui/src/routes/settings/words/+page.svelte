<script lang="ts">
	import { onMount } from 'svelte';
	import { resolve } from '$app/paths';
	import { ownWords } from '#lib/api.ts';
	import * as m from '#lib/i18n/messages.js';
	import { language as onScreen, LANGUAGES, languages } from '#lib/language.ts';
	import { blanksIn, fileOf, keepsBlanks, sentencesOf } from '#lib/sentences.ts';
	import { currentUser } from '#lib/stores.ts';

	/** One sentence at a time, so that a person can do five of them at a bus stop */
	let language = $state<string>($onScreen === 'en' ? '' : $onScreen);
	let newName = $state('');
	let begun = $state<string[]>([]);
	let english = $state.raw<Record<string, string>>({});
	let today = $state.raw<Record<string, string>>({});
	let own = $state.raw<Record<string, string>>({});
	let later = $state.raw<string[]>([]);
	let status = $state<'loading' | 'ready' | 'failed'>('loading');
	let word = $state('');
	let text = $state('');
	let busy = $state(false);
	let failed = $state(false);

	onMount(async () => {
		// Without it the languages of the app are still there
		begun = await ownWords.languages().then(
			({ data }) => data.map((l) => l.language),
			() => []
		);
	});
	const known = $derived(languages.filter((l) => l !== 'en'));
	const others = $derived([
		...new Set([...begun, language].filter((l) => l && !known.some((k) => k === l)))
	]);

	async function load(tag: string): Promise<void> {
		status = 'loading';
		later = [];
		try {
			const [en, now, mine] = await Promise.all([
				sentencesOf('en'),
				sentencesOf(tag),
				ownWords.of(tag)
			]);
			if (tag !== language) return;
			english = en;
			today = now;
			// A sentence whose English changed needs a new look
			own = Object.fromEntries(
				mine.data.filter((r) => en[r.key] === r.english).map((r) => [r.key, r.text])
			);
			status = 'ready';
		} catch {
			status = 'failed';
		}
	}
	$effect(() => {
		if (language && $currentUser) void load(language);
	});

	const keys = $derived(Object.keys(english));
	const done = $derived(keys.filter((k) => own[k] !== undefined).length);
	const key = $derived.by(() => {
		const wanted = word.trim().toLowerCase();
		if (wanted)
			return keys.find((k) =>
				[english[k], today[k], own[k]].some((t) => t?.toLowerCase().includes(wanted))
			);
		const open = keys.filter((k) => own[k] === undefined);
		return open.find((k) => !later.includes(k)) ?? open[0];
	});
	const source = $derived(key ? (english[key] ?? '') : '');
	const present = $derived(key ? (own[key] ?? today[key] ?? '') : '');
	$effect(() => {
		text = present;
	});
	const whole = $derived(keepsBlanks(source, text));

	async function save(): Promise<void> {
		if (!key) return;
		busy = true;
		failed = false;
		try {
			const { data } = await ownWords.save(language, { key, english: source, text: text.trim() });
			own = { ...own, [data.key]: data.text };
			word = '';
		} catch {
			failed = true;
		} finally {
			busy = false;
		}
	}

	function saveFile(): void {
		const url = URL.createObjectURL(
			new Blob([fileOf(english, today, own)], { type: 'application/json' })
		);
		const link = document.createElement('a');
		link.href = url;
		link.download = `${language}.json`;
		link.click();
		URL.revokeObjectURL(url);
	}
</script>

<svelte:head><title>{m.own_title()}</title></svelte:head>

<div class="mx-auto max-w-xl px-4 py-6 font-body">
	<a href={resolve('settings/phone')} class="underline">&larr; {m.phone_title()}</a>
	<h1 class="mt-3">{m.own_title()}</h1>
	<p class="mt-2">{m.own_how()}</p>

	{#if !$currentUser}
		<a href={resolve('auth/login?next=/settings/words')} class="btn btn-main mt-4">
			{m.nav_login()}
		</a>
	{:else}
		<div class="mt-4 flex flex-wrap gap-2" role="group" aria-label={m.own_language()}>
			{#each known as tag (tag)}
				<button
					lang={tag}
					class={['btn', tag === language && 'border-gray-900 font-bold']}
					aria-pressed={tag === language}
					onclick={() => (language = tag)}
				>
					{LANGUAGES[tag]}
				</button>
			{/each}
			{#each others as tag (tag)}
				<button
					class={['btn', tag === language && 'border-gray-900 font-bold']}
					aria-pressed={tag === language}
					onclick={() => (language = tag)}
				>
					{tag}
				</button>
			{/each}
		</div>
		<details class="mt-2">
			<summary class="cursor-pointer py-2 underline">{m.own_new()}</summary>
			<form
				class="mt-2 flex flex-wrap items-end gap-3"
				onsubmit={(e: SubmitEvent) => {
					e.preventDefault();
					language = newName.trim().toLowerCase().replaceAll('/', ' ');
					newName = '';
				}}
			>
				<label class="flex-1">
					{m.own_new_name()}
					<input bind:value={newName} required maxlength="40" class="field mt-1 block w-full" />
				</label>
				<button class="btn" disabled={!newName.trim()}>{m.own_begin()}</button>
			</form>
		</details>

		{#if language}
			{#if status === 'loading'}
				<p class="mt-4">{m.activity_loading()}</p>
			{:else if status === 'failed'}
				<p role="alert" class="mt-4 text-red-700">
					{m.join_failed()}
					<button class="underline" onclick={() => void load(language)}>
						{m.activity_again()}
					</button>
				</p>
			{:else}
				<p role="status" class="mt-5">
					{m.own_progress({ done: String(done), all: String(keys.length) })}
				</p>
				<progress max={keys.length} value={done} class="h-3 w-full"></progress>
				<input
					type="search"
					bind:value={word}
					placeholder={m.own_find()}
					aria-label={m.own_find()}
					class="field mt-3 w-full"
				/>
				{#if key}
					<form
						class="card mt-4 p-5"
						onsubmit={(e: SubmitEvent) => {
							e.preventDefault();
							void save();
						}}
					>
						<p class="text-gray-600">{m.own_english()}</p>
						<p class="mb-4 break-words text-lg" lang="en">{source}</p>
						<label>
							<span class="text-gray-600">{m.own_yours()}</span>
							<textarea
								bind:value={text}
								rows="3"
								maxlength="2000"
								class="field mt-1 block w-full text-lg"></textarea>
						</label>
						{#if blanksIn(source).length}
							<p class={['mt-2', !whole && 'text-red-700']}>
								{m.own_blanks({ blanks: blanksIn(source).join(' ') })}
							</p>
						{/if}
						{#if failed}<p role="alert" class="mt-2 text-red-700">{m.set_not_saved()}</p>{/if}
						<div class="mt-4 flex flex-wrap gap-3">
							<button class="btn btn-main" disabled={busy || !text.trim() || !whole}>
								{text.trim() === present && present ? `✓ ${m.own_right()}` : m.own_save()}
							</button>
							<button
								type="button"
								class="btn"
								onclick={() => {
									if (key) later = [...later.filter((k) => k !== key), key];
									word = '';
								}}
							>
								{m.own_skip()}
							</button>
						</div>
					</form>
				{:else}
					<p class="mt-4">{word.trim() ? m.search_none() : m.own_all()}</p>
				{/if}
				<p class="mt-4 text-gray-600">{m.own_when()}</p>
				{#if $currentUser.is_superuser}
					<button class="btn mt-3" onclick={saveFile}>{m.own_file()}</button>
				{/if}
			{/if}
		{/if}
	{/if}
</div>
