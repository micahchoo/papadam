<script lang="ts">
	import { onDestroy } from 'svelte';
	import { testAway, testMicrophone, testNetwork, testSpace } from '#lib/phone-test.ts';
	import type { AwayFinding, MicFinding, NetFinding, SpaceFinding } from '#lib/phone-test.ts';
	import * as m from '#lib/i18n/messages.js';

	let running = $state(false);
	let listening = $state(false);
	let mic = $state<MicFinding | null>(null);
	let space = $state<SpaceFinding | null>(null);
	let net = $state<NetFinding | null>(null);
	let away = $state<AwayFinding | null>(null);
	let sound = $state('');

	function forget(): void {
		if (sound) URL.revokeObjectURL(sound);
		sound = '';
	}
	onDestroy(forget);

	async function run(): Promise<void> {
		forget();
		mic = space = net = away = null;
		running = true;
		listening = true;
		// First, because the person must do something for it
		mic = await testMicrophone();
		listening = false;
		if (mic.is !== 'cannot') sound = URL.createObjectURL(mic.file);
		[space, net, away] = await Promise.all([testSpace(), testNetwork(), testAway()]);
		running = false;
	}

	interface Line {
		name: string;
		good: boolean;
		text: string;
	}
	const NET: Record<NetFinding, () => string> = {
		good: m.test_net_good,
		slow: m.test_net_slow,
		bad: m.test_net_bad,
		none: m.test_net_none
	};
	const AWAY: Record<AwayFinding, () => string> = {
		good: m.test_away_good,
		bad: m.test_away_bad,
		cannot: m.test_away_cannot
	};
	const lines = $derived.by((): Line[] => {
		const all: Line[] = [];
		if (mic)
			all.push({
				name: m.test_mic(),
				good: mic.is === 'good',
				text:
					mic.is === 'good'
						? m.test_mic_good()
						: mic.is === 'quiet'
							? m.test_mic_quiet()
							: m.test_mic_cannot()
			});
		if (space) {
			const size = space.is === 'unknown' ? '' : String(space.mb);
			all.push({
				name: m.test_space(),
				good: space.is !== 'bad',
				text:
					space.is === 'unknown'
						? m.test_unknown()
						: space.is === 'good'
							? m.test_space_good({ size })
							: m.test_space_bad({ size })
			});
		}
		if (net) all.push({ name: m.test_net(), good: net === 'good', text: NET[net]() });
		if (away) all.push({ name: m.test_away(), good: away === 'good', text: AWAY[away]() });
		return all;
	});
</script>

<section class="mt-10 border-t-2 border-gray-900 pt-5">
	<h2 class="mb-3 font-heading text-2xl font-bold">{m.test_title()}</h2>
	<button
		class="w-full bg-brand-primary px-6 py-4 text-lg text-white disabled:opacity-60"
		disabled={running}
		onclick={() => void run()}
	>
		{listening ? m.test_speak() : running ? m.test_running() : m.test_start()}
	</button>
	<ul class="mt-3 divide-y divide-gray-300" aria-live="polite">
		{#each lines as line, n (line.name)}
			<li class="flex gap-3 py-3">
				<span
					class="flex h-8 w-8 shrink-0 items-center justify-center rounded-full text-lg text-white {line.good
						? 'bg-green-700'
						: 'bg-amber-700'}"
					aria-hidden="true"
				>
					{line.good ? '✓' : '!'}
				</span>
				<div class="min-w-0 flex-1">
					<p class="font-bold">{line.name}: {line.good ? m.test_good() : m.test_look()}</p>
					<p>{line.text}</p>
					{#if n === 0 && sound}<audio
							controls
							src={sound}
							aria-label={m.test_mic()}
							class="mt-2 w-full"
						></audio>{/if}
				</div>
			</li>
		{/each}
	</ul>
</section>
