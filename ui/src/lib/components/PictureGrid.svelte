<script lang="ts">
	const { chosen, onchoose }: { chosen: string; onchoose: (picture: string) => void } = $props();

	/** Old phones know all of these (Emoji 5 of 2017, or before) */
	const PICTURES = [
		'🥁',
		'🎵',
		'🎤',
		'💃',
		'🎭',
		'📖',
		'🌿',
		'🌾',
		'🌳',
		'🌧️',
		'💧',
		'☀️',
		'🐄',
		'🐦',
		'🐟',
		'🐘',
		'🍲',
		'🍚',
		'🏠',
		'🙏',
		'🕌',
		'⛪',
		'🕯️',
		'🎉',
		'💍',
		'👶',
		'👵',
		'👩',
		'👨',
		'👧',
		'✊',
		'🏫',
		'🏥',
		'💊',
		'👕',
		'🏺',
		'🔨',
		'🚜',
		'🛒',
		'🚌',
		'⚖️',
		'🗳️',
		'❤️'
	];
</script>

<div class="mt-2 flex flex-wrap gap-1">
	{#each PICTURES as p (p)}
		<button
			type="button"
			class="h-11 w-11 border text-2xl {p === chosen
				? 'border-gray-900 bg-gray-200'
				: 'border-transparent hover:border-gray-400'}"
			aria-pressed={p === chosen}
			onclick={() => onchoose(p === chosen ? '' : p)}
		>
			{p}
		</button>
	{/each}
</div>
