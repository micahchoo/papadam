<script lang="ts">
	import { groups, users } from '#lib/api.ts';
	import type { Group, Role, User } from '#lib/api.ts';
	import GuestLink from './GuestLink.svelte';
	import InviteLink from './InviteLink.svelte';
	import * as m from '#lib/i18n/messages.js';

	interface Props {
		group: Group;
		meId: string;
		/** A keeper, or an administrator where no keeper is left */
		canManage: boolean;
		onchange: (group: Group) => void;
		onleave: () => void;
	}
	const { group, meId, canManage, onchange, onleave }: Props = $props();

	let adding = $state(false);
	let inviting = $state(false);
	let hosting = $state(false);
	let hellos = $state<Record<string, string>>({});

	function opened(e: Event): void {
		if (!(e.currentTarget as HTMLDetailsElement).open || !isMember) return;
		// Without them the list is still useful
		groups
			.hellos(group.id)
			.then(({ data }) => (hellos = data))
			.catch(() => undefined);
	}
	let text = $state('');
	let found = $state<User[] | null>(null);
	let confirming = $state<string | null>(null);
	let busy = $state(false);
	let error = $state('');
	let timer: ReturnType<typeof setTimeout> | undefined;

	const memberIds = $derived(new Set(group.users.map((u) => u.id)));
	const isMember = $derived(memberIds.has(meId));
	const keepers = $derived(group.users.filter((u) => u.role === 'keeper'));
	const onlyKeeper = $derived(keepers.length === 1 && keepers[0]?.id === meId);

	const ROLES: { role: Role; name: () => string }[] = [
		{ role: 'listener', name: m.role_listener },
		{ role: 'contributor', name: m.role_contributor },
		{ role: 'keeper', name: m.role_keeper }
	];
	const roleName = (role: Role) => ROLES.find((r) => r.role === role)?.name() ?? role;

	function fullName(u: User): string {
		return `${u.first_name} ${u.last_name}`.trim();
	}

	function search(): void {
		clearTimeout(timer);
		found = null;
		const wanted = text.trim();
		if (wanted.length < 2) return;
		timer = setTimeout(() => void find(wanted), 300);
	}

	async function find(wanted: string): Promise<void> {
		try {
			const { data } = await users.search(wanted);
			// A slow answer to an earlier word must not replace a newer one
			if (wanted === text.trim()) found = data.results;
		} catch {
			error = m.members_error();
		}
	}

	async function change(action: () => Promise<{ data: Group }>): Promise<boolean> {
		busy = true;
		error = '';
		try {
			onchange((await action()).data);
			return true;
		} catch {
			error = m.members_error();
			return false;
		} finally {
			busy = false;
			confirming = null;
		}
	}

	async function setRole(id: string, select: HTMLSelectElement, before: Role): Promise<void> {
		const role = select.value as Role;
		if (!(await change(() => groups.setRole(group.id, id, role)))) select.value = before;
	}

	const add = (u: User) => change(() => groups.addUser(group.id, u.id));

	async function remove(id: string): Promise<void> {
		if ((await change(() => groups.removeUser(group.id, id))) && id === meId) onleave();
	}
</script>

<details class="mt-4 border border-gray-300 bg-white font-body" ontoggle={opened}>
	<summary class="cursor-pointer px-4 py-3 font-medium">
		{m.members_title()} ({group.users.length})
	</summary>
	<div class="border-t border-gray-200 px-4 py-3">
		<p class="mb-2 text-sm text-gray-600">{m.role_help()}</p>
		<ul class="divide-y divide-gray-200">
			{#each group.users as member (member.id)}
				<li class="flex min-h-[48px] flex-wrap items-center justify-between gap-2 py-1">
					<span>
						{member.username}
						<span class="text-gray-600">
							{member.id === meId ? `(${m.members_you()})` : fullName(member)}
						</span>
					</span>
					{#if !canManage || (member.id === meId && onlyKeeper)}
						<span class="text-sm text-gray-600">{roleName(member.role)}</span>
					{:else}
						<select
							aria-label={m.role_of({ name: member.username })}
							disabled={busy}
							value={member.role}
							onchange={(e) => void setRole(member.id, e.currentTarget, member.role)}
							class="ml-auto border border-gray-300 bg-white px-2 py-2 text-sm"
						>
							{#each ROLES as r (r.role)}<option value={r.role}>{r.name()}</option>{/each}
						</select>
					{/if}
					{#if canManage && member.id !== meId}
						{#if confirming === member.id}
							<span class="flex gap-2">
								<button
									disabled={busy}
									onclick={() => void remove(member.id)}
									class="bg-red-700 px-3 py-2 text-sm text-white"
								>
									{m.members_remove_confirm({ name: member.username })}
								</button>
								<button onclick={() => (confirming = null)} class="px-3 py-2 text-sm underline">
									{m.members_cancel()}
								</button>
							</span>
						{:else}
							<button
								onclick={() => (confirming = member.id)}
								class="px-3 py-2 text-sm text-red-700 underline"
							>
								{m.members_remove()}
							</button>
						{/if}
					{/if}
					{#if hellos[member.id]}<audio
							controls
							preload="none"
							src={hellos[member.id]}
							aria-label={m.hello_of({ name: member.username })}
							class="w-full"
						></audio>{/if}
				</li>
			{/each}
		</ul>

		{#if error}<p role="alert" class="mt-2 text-red-700">{error}</p>{/if}

		{#if adding}
			<label for="member-search" class="mt-4 block">{m.members_search_label()}</label>
			<input
				id="member-search"
				type="search"
				autocomplete="off"
				bind:value={text}
				oninput={search}
				class="mb-3 mt-1 w-full border border-gray-300 bg-white px-3 py-2.5 focus:outline-none focus:ring-2 focus:ring-brand-accent"
			/>
			{#if text.trim().length < 2}
				<p class="text-sm text-gray-600">{m.members_search_hint()}</p>
			{:else if found?.length === 0}
				<p role="status">{m.members_search_none()}</p>
			{:else if found}
				<ul class="divide-y divide-gray-200">
					{#each found as person (person.id)}
						<li class="flex min-h-[48px] items-center justify-between gap-2 py-1">
							<span>{person.username} <span class="text-gray-600">{fullName(person)}</span></span>
							{#if memberIds.has(person.id)}
								<span class="text-sm text-gray-600">{m.members_already()}</span>
							{:else}
								<button
									disabled={busy}
									onclick={() => void add(person)}
									class="bg-brand-primary px-4 py-2 text-sm text-white disabled:opacity-50"
								>
									{m.members_add_button()}
								</button>
							{/if}
						</li>
					{/each}
				</ul>
			{/if}
		{/if}

		{#if inviting}<InviteLink groupId={group.id} name={group.name} />{/if}
		{#if hosting}<GuestLink groupId={group.id} name={group.name} />{/if}

		<div class="mt-4 flex flex-wrap gap-3">
			{#if canManage && !adding}
				<button
					onclick={() => (adding = true)}
					class="border border-gray-900 px-5 py-2.5 hover:bg-gray-900 hover:text-white disabled:opacity-50"
				>
					{m.members_add()}
				</button>
			{/if}
			{#if canManage && !inviting}
				<button
					onclick={() => (inviting = true)}
					class="border border-gray-900 px-5 py-2.5 hover:bg-gray-900 hover:text-white"
				>
					{m.invite_button()}
				</button>
			{/if}
			{#if canManage && !hosting}
				<button
					onclick={() => (hosting = true)}
					class="border border-gray-900 px-5 py-2.5 hover:bg-gray-900 hover:text-white"
				>
					{m.guest_button()}
				</button>
			{/if}
			{#if !isMember}
				<!-- An administrator from outside has nothing to leave -->
			{:else if onlyKeeper}
				<p class="self-center text-sm text-gray-600">{m.members_last_keeper()}</p>
			{:else if confirming === meId}
				<span class="flex flex-wrap items-center gap-2">
					<span>{m.members_leave_confirm()}</span>
					<button
						disabled={busy}
						onclick={() => void remove(meId)}
						class="bg-red-700 px-4 py-2 text-white"
					>
						{m.members_leave()}
					</button>
					<button onclick={() => (confirming = null)} class="px-3 py-2 underline">
						{m.members_cancel()}
					</button>
				</span>
			{:else}
				<button onclick={() => (confirming = meId)} class="px-3 py-2 text-red-700 underline">
					{m.members_leave()}
				</button>
			{/if}
		</div>
	</div>
</details>
