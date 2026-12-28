<script lang="ts">
	import { onMount } from 'svelte';
	import { goto } from '$app/navigation';
	import { resolve } from '$app/paths';
	import { page } from '$app/state';
	import { exhibits } from '#lib/api.ts';
	import type { Exhibit } from '#lib/api.ts';
	import AddParts from '#lib/components/AddParts.svelte';
	import VoiceField from '#lib/components/VoiceField.svelte';
	import { nameOfStep, stepsOf } from '#lib/exhibit-steps.ts';
	import type { Step } from '#lib/exhibit-steps.ts';
	import * as m from '#lib/i18n/messages.js';
	import { exhibitEnabled, isAuthenticated } from '#lib/stores.ts';

	const uuid = $derived(page.params['uuid'] ?? '');

	let exhibit = $state<Exhibit | null>(null);
	let steps = $state<Step[]>([]);
	let gone = $state(false);
	let busy = $state(false);
	let failed = $state(false);
	let saved = $state(false);
	let sure = $state(false);

	onMount(async () => {
		if (!$exhibitEnabled || !$isAuthenticated) {
			await goto($exhibitEnabled ? resolve('auth/login') : resolve(''));
			return;
		}
		try {
			const { data } = await exhibits.get(uuid);
			steps = await stepsOf(data.blocks);
			exhibit = data;
		} catch {
			gone = true;
		}
	});

	/** One change at a time: the order of the parts depends on the one before */
	async function change(action: () => Promise<unknown>): Promise<void> {
		busy = true;
		failed = saved = false;
		try {
			await action();
			saved = true;
		} catch {
			failed = true;
		} finally {
			busy = false;
		}
	}

	const save = (e: SubmitEvent) => {
		e.preventDefault();
		void change(async () => {
			if (!exhibit) return;
			const { title, description, is_public } = exhibit;
			await exhibits.update(uuid, {
				title: title.trim(),
				description: description.trim(),
				is_public
			});
		});
	};

	const add = (what: { media: string } | { note: string }) =>
		void change(async () => {
			const { data } = await exhibits.blocks.create(uuid, {
				block_type: 'media' in what ? 'media' : 'annotation',
				media_uuid: 'media' in what ? what.media : null,
				annotation_uuid: 'note' in what ? what.note : null,
				caption: '',
				order: Math.max(-1, ...steps.map((s) => s.block.order)) + 1
			});
			steps = [...steps, ...(await stepsOf([data]))];
		});

	const move = (at: number, by: 1 | -1) =>
		void change(async () => {
			const next = [...steps];
			next.splice(at + by, 0, ...next.splice(at, 1));
			const { data } = await exhibits.blocks.reorder(
				uuid,
				next.map((s) => s.block.id)
			);
			steps = next.map((s) => ({ ...s, block: data.find((b) => b.id === s.block.id) ?? s.block }));
		});

	const takeOut = (id: number) =>
		void change(async () => {
			await exhibits.blocks.delete(uuid, id);
			steps = steps.filter((s) => s.block.id !== id);
		});

	const remove = () =>
		void change(async () => {
			await exhibits.delete(uuid);
			await goto(resolve('exhibits'));
		});

	const field = 'mb-4 mt-1 w-full border border-gray-300 bg-white px-3 py-2.5';
</script>

<div class="mx-auto max-w-3xl px-4 py-8 pb-24 font-body">
	{#if gone}<p role="alert" class="text-red-700">{m.exhibit_gone()}</p>
	{:else if !exhibit}<p class="text-gray-600">{m.activity_loading()}</p>
	{:else}
		<a href={resolve(`exhibits/${uuid}`)} class="text-sm underline">
			&larr; {exhibit.title || m.back_button()}
		</a>

		<h1 class="mb-6 mt-2 font-heading text-3xl font-black tracking-tight">{m.exedit_title()}</h1>

		<form onsubmit={save}>
			<label>
				{m.upload_name()}<input required maxlength="255" bind:value={exhibit.title} class={field} />
			</label>
			<label>
				{m.upload_description()}<textarea rows="3" bind:value={exhibit.description} class={field}
				></textarea>
			</label>
			<label class="mb-4 flex items-center gap-3">
				<input
					type="checkbox"
					class="h-5 w-5"
					bind:checked={exhibit.is_public}
				/>{m.exhibits_everyone()}
			</label>
			<button disabled={busy} class="bg-brand-primary px-6 py-3 text-white disabled:opacity-50">
				{m.edit_save()}
			</button>
		</form>

		<section class="mt-8 border-t-2 border-gray-900 pt-5">
			<h2 class="font-heading text-2xl font-bold">{m.story_whole()}</h2>
			<p class="mb-3 text-gray-700">{m.story_note()}</p>
			<VoiceField
				label={m.story_whole()}
				url={exhibit.story}
				removeLabel={m.story_remove()}
				save={async (file: File) => (await exhibits.setStory(uuid, file)).data.story}
				remove={async () => (await exhibits.removeStory(uuid)).data.story}
				onchange={(url: string) => {
					if (exhibit) exhibit.story = url;
				}}
			/>
		</section>

		<section class="mt-8 border-t-2 border-gray-900 pt-5">
			<h2 class="mb-3 font-heading text-2xl font-bold">{m.exedit_parts()}</h2>
			{#if steps.length === 0}<p class="text-gray-600">{m.exhibit_no_blocks()}</p>{/if}
			<ol class="space-y-3">
				{#each steps as step, at (step.block.id)}
					{const name = $derived(nameOfStep(step) || m.walk_gone())}
					<li class="border border-gray-300 bg-white p-3">
						<div class="flex items-center gap-2">
							<span class="min-w-0 flex-1 break-words font-bold">{at + 1}. {name}</span>
							<button
								disabled={busy || at === 0}
								aria-label={m.exedit_up({ name })}
								class="h-11 w-11 shrink-0 border border-gray-400 disabled:opacity-30"
								onclick={() => move(at, -1)}
							>
								▲
							</button>
							<button
								disabled={busy || at === steps.length - 1}
								aria-label={m.exedit_down({ name })}
								class="h-11 w-11 shrink-0 border border-gray-400 disabled:opacity-30"
								onclick={() => move(at, 1)}
							>
								▼
							</button>
						</div>
						<label class="mt-2 block text-sm">
							{m.exedit_caption()}
							<textarea
								rows="2"
								value={step.block.caption}
								class="mt-1 w-full border border-gray-300 px-3 py-2 text-base"
								onchange={(e: Event) => {
									const caption = (e.currentTarget as HTMLTextAreaElement).value;
									void change(async () => {
										step.block = (
											await exhibits.blocks.setCaption(uuid, step.block.id, caption)
										).data;
									});
								}}></textarea>
						</label>
						<details class="mt-1">
							<summary class="cursor-pointer py-2 underline">
								{step.block.story ? '🔊 ' : ''}{m.story_step()}
							</summary>
							<div class="py-2">
								<VoiceField
									label={m.story_step()}
									url={step.block.story}
									removeLabel={m.story_remove()}
									save={async (file: File) =>
										(await exhibits.blocks.setStory(uuid, step.block.id, file)).data.story}
									remove={async () =>
										(await exhibits.blocks.removeStory(uuid, step.block.id)).data.story}
									onchange={(url: string) => (step.block.story = url)}
								/>
							</div>
						</details>
						<button
							disabled={busy}
							class="py-2 text-red-700 underline"
							aria-label="{m.exedit_remove()}: {name}"
							onclick={() => takeOut(step.block.id)}
						>
							{m.exedit_remove()}
						</button>
					</li>
				{/each}
			</ol>
		</section>

		<section class="mt-8 border-t-2 border-gray-900 pt-5">
			<h2 class="mb-3 font-heading text-2xl font-bold">{m.exedit_add()}</h2>
			<AddParts groupId={exhibit.group} {busy} onadd={add} />
		</section>

		<section class="mt-8 border-t-2 border-gray-900 pt-5">
			{#if sure}
				<p class="mb-3">{m.exedit_delete_sure()}</p>

				<button disabled={busy} class="bg-red-700 px-5 py-3 text-white" onclick={remove}>
					{m.exedit_delete_yes()}
				</button>

				<button class="ml-3 px-3 py-3 underline" onclick={() => (sure = false)}>
					{m.exhibits_cancel()}
				</button>
			{:else}
				<button class="py-2 text-red-700 underline" onclick={() => (sure = true)}>
					{m.exedit_delete()}
				</button>
			{/if}
		</section>

		<!-- Always in view: the change may be far down the page -->
		{#if failed}<p
				role="alert"
				class="fixed inset-x-0 bottom-0 z-40 bg-red-700 p-3 text-center text-white"
			>
				{m.exhibits_not_changed()}
			</p>
		{:else if saved}<p
				role="status"
				class="fixed inset-x-0 bottom-0 z-40 bg-gray-900 p-3 text-center text-white"
			>
				{m.exedit_saved()}
			</p>{/if}
	{/if}
</div>
