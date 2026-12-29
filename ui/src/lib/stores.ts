/**
 * papadam Svelte stores
 *
 * Single source of truth for reactive UI state.
 * Used by components via the $store shorthand and by lib/crdt.ts.
 *
 * Architecture boundary: may import from $lib/config, $lib/crdt, $lib/language
 * and $lib/this-phone.
 * Components should never import axios or api.ts directly for state.
 */

import { language } from '#lib/language.ts';
import { lowData } from '#lib/this-phone.ts';
import { writable, derived } from 'svelte/store';
import type { UIConfig, Me, Group, MediaStore, AnnotationType, MediaQuality } from '#lib/api.ts';

// ── Auth ──────────────────────────────────────────────────────────────────────

/** Authenticated user, null when logged out. */
export const currentUser = writable<Me | null>(null);

/** True when a user object is loaded. */
export const isAuthenticated = derived(currentUser, ($u) => $u !== null);

// ── Roles ─────────────────────────────────────────────────────────────────────
// The API enforces these rules (common/permissions.py). Here they only decide
// which buttons a person sees. Refresh currentUser after a role changes.

const roleIn = (me: Me | null, groupId: number) => me?.groups.find((g) => g.id === groupId)?.role;

/** $canAdd(groupId): may the person add recordings and notes here? */
export const canAdd = derived(currentUser, ($me) => (groupId: number): boolean => {
	const role = roleIn($me, groupId);
	return role === 'contributor' || role === 'keeper';
});

/** $canChange(groupId, authorId): contributors change their own things, keepers everything. */
export const canChange = derived(
	currentUser,
	($me) =>
		(groupId: number, authorId: string | null | undefined): boolean => {
			const role = roleIn($me, groupId);
			return role === 'keeper' || (role === 'contributor' && authorId === $me?.id);
		}
);

// ── Group / Collection context ────────────────────────────────────────────────

/** The collection the user is currently browsing. */
export const selectedGroup = writable<Group | null>(null);

/** Alias used by existing components for the current group details. */
export const selectedGroupDetails = selectedGroup;

// ── Media list for the current group ─────────────────────────────────────────

/**
 * List of media items in the currently-selected group.
 * Populated by the group detail page on load; read by SearchSort + UploadMediaModal.
 */
export const groupMediaList = writable<MediaStore[]>([]);

/** An upload that is sent twice gives the recording that is there already, and a list
 * that holds one twice cannot be shown. */
export const addToGroupMedia = (made: MediaStore): void =>
	groupMediaList.update((list) => [...list.filter((r) => r.uuid !== made.uuid), made]);

/**
 * Alias used by existing components.
 * Naming kept from the original stores.js for backward compatibility.
 */
export const selectedGroupMedia = groupMediaList;

// ── Playback state ───────────────────────────────────────────────────────────

/**
 * Duration of the currently loaded media in seconds.
 * Set by MediaPlayer on loadedmetadata; read by UploadAnnotationModal.
 */
export const selectedMediaDuration = writable<number | null>(null);

/**
 * Current playback position in seconds.
 * Updated on timeupdate by the player; pushed to CRDT awareness by the route.
 */
export const playbackPosition = writable<number>(0);

// ── UIConfig ──────────────────────────────────────────────────────────────────

/** Instance UIConfig loaded from /api/v1/uiconfig/ on mount. */
export const uiConfig = writable<UIConfig | null>(null);

/** True when the Exhibits feature is enabled (UIConfig.exhibit_config.enabled; default true). */
export const exhibitEnabled = derived(uiConfig, ($c) => $c?.exhibit_config.enabled ?? true);

/**
 * Annotation types allowed by UIConfig.annotations_config.
 * 'text' is always present. When UIConfig is not yet loaded, all types are shown.
 */
export const allowedAnnotationTypes = derived(uiConfig, ($c): AnnotationType[] => {
	if (!$c) return ['text', 'image', 'audio', 'video', 'media_ref'];
	const types: AnnotationType[] = ['text'];
	if ($c.annotations_config.allow_images) types.push('image');
	if ($c.annotations_config.allow_audio) types.push('audio');
	if ($c.annotations_config.allow_video) types.push('video');
	if ($c.annotations_config.allow_media_ref) types.push('media_ref');
	return types;
});

/** Skip-seconds pair [backward, forward] from UIConfig.player_controls; default [10, 30]. */
export const playerSkipSeconds = derived(
	uiConfig,
	($c): [number, number] => $c?.player_controls.skip_seconds ?? [10, 30]
);

/** Whether to show the transcript text panel; default false (Phase 5 if needed). */
export const showTranscript = derived(
	uiConfig,
	($c): boolean => $c?.player_controls.show_transcript ?? false
);

/** Whether to show an audio waveform; default false. Renderer is Phase 5 — store exists for gating. */
export const showWaveform = derived(
	uiConfig,
	($c): boolean => $c?.player_controls.show_waveform ?? false
);

/** What this phone needs, else what the site says; default 'auto'. */
export const defaultQuality = derived([uiConfig, lowData], ([$c, $low]): MediaQuality =>
	$low ? 'low' : ($c?.player_controls.default_quality ?? 'auto')
);

/** BCP-47 locale for dates and numbers: the language of the screens; default 'en-GB'. */
export const dateLocale = derived([uiConfig, language], ([$c, $language]): string =>
	$language === 'en' ? $c?.language || 'en-GB' : `${$language}-IN`
);
