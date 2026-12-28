<script lang="ts">
	import { onMount } from 'svelte';
	import { goto } from '$app/navigation';
	import { resolve } from '$app/paths';
	import { fieldError, secondStep } from '#lib/api.ts';
	import QrCode from '#lib/components/QrCode.svelte';
	import * as m from '#lib/i18n/messages.js';
	import { currentUser } from '#lib/stores.ts';

	let on = $state<boolean | null>(null);
	/** Both live only in the memory of this page */
	let made = $state<{ secret: string; address: string } | null>(null);
	let spare = $state<string[]>([]);
	let password = $state('');
	let code = $state('');
	let busy = $state(false);
	let error = $state('');

	async function run(action: () => Promise<void>): Promise<void> {
		busy = true;
		error = '';
		try {
			await action();
			code = password = '';
		} catch (err) {
			error = fieldError(err, 'password')
				? m.account_wrong_password()
				: fieldError(err, 'code')
					? m.login_code_wrong()
					: m.join_failed();
		} finally {
			busy = false;
		}
	}
	onMount(() => {
		if (!$currentUser) return void goto(resolve('auth/login'));
		void run(async () => {
			on = (await secondStep.isOn()).data.on;
		});
	});

	const begin = () =>
		run(async () => {
			made = (await secondStep.begin(password)).data;
		});
	const turnOn = () =>
		run(async () => {
			({ spare } = (await secondStep.turnOn(code)).data);
			made = null;
			on = true;
		});
	const turnOff = () =>
		run(async () => {
			await secondStep.turnOff(password, code);
			spare = [];
			on = false;
		});
</script>

{#snippet passwordField()}
	<label class="mb-4 block">
		{m.account_current_password()}
		<input
			type="password"
			autocomplete="current-password"
			required
			bind:value={password}
			class="field mt-1 block w-full"
		/>
	</label>
{/snippet}
{#snippet codeField()}
	<label class="mb-4 block">
		{m.login_code()}
		<input
			autocomplete="one-time-code"
			autocapitalize="none"
			required
			bind:value={code}
			class="field mt-1 block w-full"
		/>
	</label>
{/snippet}

<svelte:head><title>{m.safer_title()}</title></svelte:head>

<div class="mx-auto max-w-xl px-4 py-6 font-body">
	<div class="print:hidden">
		<a href={resolve('settings/account')} class="underline">&larr; {m.account_title()}</a>
		<h1 class="mt-3">{m.safer_title()}</h1>
		<p class="mt-2">{m.safer_note()}</p>
	</div>

	{#if spare.length}
		<section class="card mt-6 p-5">
			<p role="status" class="font-semibold">{m.safer_spare()}</p>
			<ul class="my-4 grid grid-cols-2 gap-2 font-mono text-xl">
				{#each spare as one (one)}<li>{one}</li>{/each}
			</ul>
			<button class="btn print:hidden" onclick={() => window.print()}>{m.labels_print()}</button>
		</section>
	{/if}

	<div class="mt-6 print:hidden">
		{#if on === null && !error}
			<p>{m.activity_loading()}</p>
		{:else if on}
			<p class="mb-4 font-semibold">✓ {m.safer_is_on()}</p>
			<div class="tools">
				<details>
					<summary>{m.safer_off()}</summary>
					<form
						onsubmit={(e: SubmitEvent) => {
							e.preventDefault();
							void turnOff();
						}}
					>
						{@render passwordField()}
						{@render codeField()}
						<button class="btn btn-warn" disabled={busy}>{m.safer_off()}</button>
					</form>
				</details>
			</div>
		{:else if made}
			<p class="mb-3 text-lg font-semibold">{m.safer_scan()}</p>
			<QrCode text={made.address} label={m.safer_scan()} />
			<p class="mt-3"><a href={made.address} class="underline">{m.safer_same()}</a></p>
			<p class="mb-6 mt-2 break-all font-mono text-sm">{made.secret}</p>
			<form
				onsubmit={(e: SubmitEvent) => {
					e.preventDefault();
					void turnOn();
				}}
			>
				<p class="mb-3 text-lg font-semibold">{m.safer_type()}</p>
				{@render codeField()}
				<button class="btn btn-main" disabled={busy}>{m.safer_on()}</button>
			</form>
		{:else if on === false}
			<p class="mb-3">{m.safer_app()}</p>
			<p class="mb-4">{m.safer_card()}</p>
			<form
				onsubmit={(e: SubmitEvent) => {
					e.preventDefault();
					void begin();
				}}
			>
				{@render passwordField()}
				<button class="btn btn-main" disabled={busy}>{m.safer_start()}</button>
			</form>
		{/if}
		{#if error}<p role="alert" class="mt-4 text-red-700">{error}</p>{/if}
	</div>
</div>
