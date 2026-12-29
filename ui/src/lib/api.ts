/**
 * papadam API client
 *
 * Single import point for all HTTP calls in the UI.
 * No component should import axios directly.
 *
 * Base URL is read from /config.json at runtime (injected by deploy/startup.sh),
 * falling back to the VITE_API_URL env variable for local dev.
 */

import type { GroupMark } from '#lib/mark.ts';
import { resolve } from '$app/paths';
import axios from 'axios';
import type { AxiosResponse, InternalAxiosRequestConfig } from 'axios';
import {
	comesBack,
	forgetTokens,
	ownerOf,
	newId,
	putInOutbox,
	renewAccess,
	saveTokens,
	onMobileData,
	WaitsInOutbox,
	waitsForWifi
} from '#lib/outbox.ts';
import { canKeep, eraseKept, eraseKeptOfOthers, OWNERLESS_CACHE } from '#lib/kept-lock.ts';
import type { ArchiveNumbers } from '#lib/numbers.ts';
import type { AskNewTokens, Waiting } from '#lib/outbox.ts';
import { withNext } from '#lib/next.ts';
import { isShared } from '#lib/this-phone.ts';

// ── Types ─────────────────────────────────────────────────────────────────────

export interface User {
	id: string;
	username: string;
	first_name: string;
	last_name: string;
}

/** UserMEApiSerializer — the signed-in person */
export interface Me extends User {
	email: string;
	is_superuser: boolean;
	groups: { id: number; name: string; is_public: boolean; role: Role }[];
}

/** What a person may do in a collection. The rules are in $lib/stores and in the API. */
export type Role = 'listener' | 'contributor' | 'keeper';

export interface Member extends User {
	role: Role;
}
export interface Tag {
	id: number;
	name: string;
	count: number;
}

export interface PartialUpload {
	id: string;
	part_size: number;
	/** The numbers of the parts that the server has */
	received: number[];
}

export type InviteRole = Exclude<Role, 'keeper'>;

export interface Invite {
	token: string;
	role: InviteRole;
	expires_at: string;
}

/** What a person sees who opens the link */
export interface Invitation {
	group: number;
	name: string;
	role: InviteRole;
	is_member: boolean;
}

/** See scripts/update.sh, which writes it */
export interface UpdateState {
	/** Nobody listens to a wish while this is false */
	ready: boolean;
	wish: '' | 'look' | 'update';
	state:
		| ''
		| 'backup'
		| 'updating'
		| 'done'
		| 'no_source'
		| 'no_network'
		| 'changed_here'
		| 'backup_failed'
		| 'went_back'
		| 'failed';
	/** Seconds since 1970 */
	at: number;
	version: string;
	count: number;
	news: string[];
}

/** One part of the site, and whether it works; see health.py */
export interface HealthRow {
	name: 'storage' | 'worker' | 'conversions' | 'disk' | 'files' | 'backup' | 'email';
	/** off: nobody has set it up */
	state: 'good' | 'bad' | 'off';
	number?: number;
	at?: string;
	/** What to look at first; without a name when it is in a closed collection */
	items?: { recording: string; collection: string; size: number; link: string }[];
}

/** The fingerprint of a stored file; see common/proof.py */
export interface FileProof {
	size: number;
	sha256: string;
	since: string;
	checked_at: string;
	state: 'good' | 'changed' | 'missing';
}

export type TableProblem = 'not_found' | 'double' | 'twice' | 'bad_date' | 'too_long' | 'not_yours';

/** What a table changes, or did change; see importexport/table.py */
export interface TableAnswer {
	changed: { uuid: string; name: string; changes: { what: string; old: string; new: string }[] }[];
	problems: { row: number; name: string; problem: TableProblem }[];
	stored: boolean;
}

interface BinItem {
	uuid: string;
	name: string;
	delete_at: string | null;
}

export interface Bin {
	things: BinItem[];
	to_do: BinItem[];
	recordings: MediaStore[];
	notes: Annotation[];
}

/** How much arrived on one day; days without anything are left out. */
export interface DailyStat {
	/** YYYY-MM-DD */
	created_date: string;
	total: number;
}

/** value: number of recordings and notes with the tag, or with both tags */
export type Licence = '' | 'ask' | 'by-nc-nd' | 'by' | 'cc0';

export interface TagPicture {
	id: number;
	name: string;
	picture: string;
}
export interface Speaker {
	name: string;
	count: number;
}

export interface TagGraph {
	nodes: { id: number; name: string; value: number }[];
	links: { source: number; target: number; value: number }[];
}

export type QuestionType = 'text' | 'number';

/** One stored answer; it keeps the text of its question. */
export interface ExtraGroupAnswer {
	question_id: number;
	question: string;
	question_type: QuestionType;
	question_mandatory: boolean;
	response: string;
}

/** QuestionsSerializer — common.models.Question */
export interface Question {
	id: number;
	question: string;
	question_type: QuestionType;
	question_mandatory: boolean;
}

export interface Group {
	id: number;
	name: string;
	description: string;
	is_public: boolean;
	is_active: boolean;
	/** MemberSerializer — each person with their role here */
	users: Member[];
	/** QuestionsSerializer(many=True) — field name matches model: extra_group_questions */
	extra_group_questions: Question[];
	delete_wait_for: number;
	/** When a deleted collection will be erased; null if nobody deleted it. */
	delete_at: string | null;
	/** Only tags that a keeper gave a picture */
	tag_pictures?: TagPicture[];
	/** Empty while no keeper chose it; read it with markOf() */
	mark?: Partial<GroupMark>;
	map_picture?: string | null;
	users_count?: number;
	media_count?: number;
	created_at: string;
	updated_at: string;
}

/** GroupInListSerializer — the list leaves out what only the page of one collection shows */
export type GroupInList = Omit<Group, 'users' | 'extra_group_questions' | 'tag_pictures'>;

/** One line of what somebody says */
export interface SpokenLine {
	start: number;
	end: number;
	text: string;
}

export type MediaProcessingStatus =
	| 'Yet to process'
	| 'Video identified'
	| 'Audio identified'
	| 'Processing started'
	| 'Processing completed'
	| 'Processing error'
	| 'Media unknown'
	| 'Stream uploading'
	| 'Stream completed'
	| 'Stream upload error';

/** A named part of a recording, from this second on */
export interface Chapter {
	start: number;
	name: string;
	/** One emoji, or empty */
	picture: string;
}

/** A name, and a spot in percent of the picture of the map */
export interface Place {
	place: string;
	map_x: number | null;
	map_y: number | null;
}

export interface OwnMap {
	/** Empty when the collection has none */
	picture: string;
	recordings: (Place & Pick<MediaStore, 'uuid' | 'name' | 'speaker'>)[];
}

export interface MediaStore extends Partial<Place> {
	/** Only in the answer of a search: the first places where the word is said */
	said?: Pick<SpokenLine, 'start' | 'text'>[];
	id: number;
	uuid: string;
	name: string;
	description: string;
	upload: string | null;
	tags: Tag[];
	is_public: boolean;
	/** What a page about a recording needs of its collection; the members are not in it */
	group: Pick<
		Group,
		'id' | 'name' | 'is_public' | 'mark' | 'map_picture' | 'extra_group_questions'
	>;
	orig_name: string;
	/** With less wind and hum; empty when nobody made it */
	clean_sound?: string | null;
	/** Not in a copy that a phone kept from before parts existed */
	chapters?: Chapter[];
	turns?: Chapter[];
	orig_size: number;
	file_extension: string;
	media_processing_status: MediaProcessingStatus;
	created_at: string;
	updated_at: string;
	/** Nested User object — MediaStoreSerializer uses UserSerializer */
	created_by: User | null;
	/** A visitor without an account sent it */
	from_guest?: boolean;
	/** WebVTT caption URL — set by transcribe worker after Whisper finishes, empty string if not yet transcribed. */
	transcript_vtt_url: string;
	/** The converted streams, for every phone and network. Empty: play the upload. */
	stream_url: string;
	/** The conversion failed or got stuck, and may be tried again */
	conversion_failed: boolean;
	/** When the speaker said yes; null when nobody recorded it */
	consent_at: string | null;
	/** Whose voice it is; empty when nobody wrote it */
	speaker: string;
	/** What is spoken; not in a copy that a phone kept from before it existed */
	language?: string;
	/** When it was: "1974", "1974-05" or "1974-05-12"; empty when nobody said it */
	happened: string;
	/** How others may use it; empty when nobody said it */
	licence: Licence;
	/** Words before a hard story; empty when there is no warning */
	warning: string;
	/** Only members can hear it until this day, for example 2027-03-01 */
	opens_on: string | null;
	/** A photo to recognise the recording in a list */
	cover: string | null;
	/** The same photo for a list; not there for a photo that was stored before it existed */
	cover_small?: string | null;
	/** How loud each part is, 0 to 100; empty until the conversion is finished */
	sound_shape: number[];
	/** Only for a recording in the bin: when it will be erased */
	delete_at?: string | null;
	extra_group_response: ExtraGroupAnswer[] | null;
}

export type AnnotationType = 'text' | 'image' | 'audio' | 'video' | 'media_ref';

/** Maximum reply nesting depth (0-indexed: root=0, reply=1, reply-to-reply=2). */
export const MAX_REPLY_DEPTH = 2;

export interface Annotation {
	id: number;
	uuid: string;
	media_reference_id: string;
	media_target: string;
	annotation_text: string;
	annotation_image: string | null;
	annotation_audio: string | null;
	annotation_video: string | null;
	annotation_type: AnnotationType;
	reply_to: number | null;
	/** It waits for an answer until somebody replies */
	/** A person said or wrote who this is */
	names_person?: boolean;
	/** The words of this part, said once more */
	said_again?: '' | 'slow' | 'translation';
	/** The language of a translation */
	said_in?: string;
	is_question?: boolean;
	media_ref_uuid: string | null;
	/** Only for a note in the bin: when it will be erased */
	delete_at?: string | null;
	tags: Tag[];
	created_at: string;
	updated_at: string;
	/** Nested User object — AnnotationSerializer uses UserSerializer */
	created_by: User | null;
	group: number | null;
}

export type ExhibitBlockType = 'media' | 'annotation';

export interface ExhibitBlock {
	id: number;
	block_type: ExhibitBlockType;
	media_uuid: string | null;
	annotation_uuid: string | null;
	caption: string;
	/** The voice of a guide; empty when there is none */
	story: string;
	order: number;
	created_at: string;
	/**
	 * What it shows, only in the answer for one exhibit. null: it is gone, or this
	 * person may not open it. Absent: a part that was just added, or an old answer
	 * that the phone kept.
	 */
	recording?: MediaStore | null;
	note?: Annotation | null;
}

export interface Exhibit {
	id: number;
	uuid: string;
	title: string;
	description: string;
	/** The voice of a guide for the whole; empty when there is none */
	story: string;
	group: number;
	is_public: boolean;
	created_by: string | null;
	blocks: ExhibitBlock[];
	created_at: string;
	updated_at: string;
}

// ── UIConfig types ─────────────────────────────────────────────────────────────

export type UIConfigProfile = 'standard' | 'icon' | 'voice' | 'high-contrast';
export type UIConfigColorScheme = 'default' | 'warm' | 'cool' | 'high-contrast';
export type MediaQuality = 'low' | 'medium' | 'high' | 'auto';
export type TimeRangeInput = 'slider' | 'timestamp' | 'tap';

interface UIConfigPlayerControls {
	skip_seconds: [number, number];
	show_waveform: boolean;
	show_transcript: boolean;
	default_quality: MediaQuality;
}

interface UIConfigAnnotations {
	allow_images: boolean;
	allow_audio: boolean;
	allow_video: boolean;
	allow_media_ref: boolean;
	time_range_input: TimeRangeInput;
}

interface UIConfigExhibit {
	enabled: boolean;
}

export interface UIConfig {
	/** Only in the answer to GET: may this person store it? */
	may_change?: boolean;
	profile: UIConfigProfile;
	brand_name: string;
	brand_logo_url: string;
	primary_color: string;
	accent_color: string;
	language: string;
	icon_set: string;
	font_scale: number;
	color_scheme: UIConfigColorScheme;
	voice_enabled: boolean;
	offline_first: boolean;
	player_controls: UIConfigPlayerControls;
	annotations_config: UIConfigAnnotations;
	exhibit_config: UIConfigExhibit;
	updated_at: string | null;
}

/**
 * Response from archive.create() — MediaStore fields plus the ARQ job ID
 * for the HLS conversion task (null when no conversion is needed, e.g. unknown type).
 */
export type MediaCreateResponse = MediaStore & { job_id: string | null };

/** folders: opens without papad. The others are for another papad. */
export type ExportKind = 'group' | 'archive' | 'annotation' | 'folders';

export type ImportScope =
	| { type: 'auto' }
	| {
			type: 'group';
			name?: string;
			description?: string;
			is_public?: boolean;
	  }
	| { type: 'archive'; import_into_group: number }
	| { type: 'annotation'; import_for_media: string };

export interface IERequest {
	request_id: string;
	requested_at: string;
	request_type: 'import' | 'export';
	/** With is_complete: whether it worked. If not, detail holds the reason. */
	is_authorized: boolean;
	is_complete: boolean;
	ie_metadata: Record<string, unknown>;
	completed_at: string;
	detail: string | null;
	requested_file: string | null;
}

export interface PaginatedResponse<T> {
	count: number;
	next: string | null;
	previous: string | null;
	results: T[];
}

export interface TokenPair {
	access: string;
	refresh: string;
}

// ── Client setup ──────────────────────────────────────────────────────────────

/** What /config.json tells; deploy/startup.sh makes it */
export interface SiteConfig {
	API_URL?: string;
	CRDT_URL?: string;
	EMAIL?: boolean;
}

let siteConfigAsked: Promise<SiteConfig> | null = null;

/** Asks once for the whole page. After a bad network or a busy server the next caller asks again. */
export function siteConfig(): Promise<SiteConfig> {
	siteConfigAsked ??= askSiteConfig().catch((err: unknown) => {
		siteConfigAsked = null;
		throw err;
	});
	return siteConfigAsked;
}

/** Start from what the last visit saved; follow with siteConfigAgain() */
export function beginWithSite(saved: SiteConfig): void {
	siteConfigAsked = Promise.resolve(saved);
}

/** Asks the server, whatever we know. A good answer counts from then on; null: there was none. */
export async function siteConfigAgain(): Promise<SiteConfig | null> {
	try {
		const resp = await fetch(siteConfigUrl());
		// The login page of a Wi-Fi is not an answer
		const site = resp.ok ? ((await resp.json()) as SiteConfig | null) : null;
		if (site) siteConfigAsked = Promise.resolve(site);
		return site;
	} catch {
		return null;
	}
}

export const siteConfigUrl = (): string => `${resolve('')}config.json`;

async function askSiteConfig(): Promise<SiteConfig> {
	const resp = await fetch(siteConfigUrl());
	if (resp.status >= 500) throw new Error(`[dev] config.json: ${resp.status}`);
	try {
		return ((await resp.json()) as SiteConfig | null) ?? {};
	} catch {
		// A site without the file; to ask again would not help
		return {};
	}
}

let baseURL = import.meta.env.VITE_API_URL ?? '';
const http = axios.create({ baseURL });

// Asked at the first request, not when the module loads: tests load it many times.
async function ensureBaseUrl(): Promise<void> {
	if (import.meta.env.VITE_API_URL) return;
	try {
		baseURL = (await siteConfig()).API_URL ?? '';
	} catch {
		// Try the address that we have; the next request asks again
	}
	http.defaults.baseURL = baseURL;
}

/** The last answers of the server; the service worker writes them */
export const ANSWERS_CACHE = 'api-cache';

/**
 * Forget everything about the signed-in person on this device: tokens, and the
 * recordings and lists that the service worker saved. Phones are shared.
 */
export async function clearSession(): Promise<void> {
	await forgetLogin();
	await eraseKept();
}

/**
 * The login is over, but the person did not end it: a phone that was away for a week.
 * What they keep stays, locked, until they log in again; see kept-lock.ts.
 */
export async function loseSession(): Promise<void> {
	const forgotten = await forgetLogin();
	if (!forgotten || isShared()) await eraseKept();
	else if (canKeep()) await caches.delete(OWNERLESS_CACHE);
}

/** False: the service worker may still know the person */
async function forgetLogin(): Promise<boolean> {
	localStorage.removeItem('access_token');
	localStorage.removeItem('refresh_token');
	const forgotten = await forgetTokens();
	await forgetAnswers();
	return forgotten;
}

async function forgetAnswers(): Promise<void> {
	if (!canKeep()) return;
	await Promise.all([ANSWERS_CACHE, 'media-cache'].map((name) => caches.delete(name)));
}

// Attach access token and resolve base URL on every request
http.interceptors.request.use(async (config) => {
	await ensureBaseUrl();
	// axios filled this in before we knew the address
	config.baseURL = baseURL;
	const token = localStorage.getItem('access_token');
	if (token) config.headers.Authorization = `Bearer ${token}`;
	return config;
});

interface RetryableConfig extends InternalAxiosRequestConfig {
	_retry?: boolean;
}

/** Null: the server refuses. A bad network or a busy server throws. */
const askNewTokens: AskNewTokens = async (refresh) => {
	try {
		return (await http.post<TokenPair>('/auth/jwt/refresh/', { refresh })).data;
	} catch (err) {
		if (axios.isAxiosError(err) && err.response?.status === 401) return null;
		throw err;
	}
};

/** Pages that people open from a link, often without an account */
const LINKED =
	/^((receipt|guest|take-back|join|numbers)\/|(groups\/\d+(\/media\/[^/]+)?|exhibits\/[^/]+)\/?$)/;
/** Then the page still asks things without the login, and a refusal must not lead elsewhere */
let opensAgain = false;

/** Shows a linked page as a visitor sees it; when a visitor may not, the next refusal comes here too */
function leaveWithoutLogin(hadLogin: boolean): void {
	const { pathname, search } = window.location;
	if (hadLogin && LINKED.test(pathname.slice(resolve('').length))) {
		opensAgain = true;
		window.location.reload();
	} else {
		window.location.href = withNext(resolve('auth/login'), pathname + search);
	}
}

/** The first token may be one that the service worker got long ago, and that ended too */
const NEW_TOKENS_TO_TRY = 2;

// Get a new token on 401 and send the request again; go to the login page when there is none
http.interceptors.response.use(
	(r) => r,
	async (rawErr: unknown) => {
		if (!axios.isAxiosError(rawErr)) {
			return Promise.reject(rawErr instanceof Error ? rawErr : new Error(String(rawErr)));
		}
		const original = rawErr.config as RetryableConfig | undefined;
		// A wrong password or an old refresh token: a new token cannot help
		const aboutTokens = original?.url?.startsWith('/auth/jwt/') ?? false;
		if (rawErr.response?.status !== 401 || !original || original._retry || aboutTokens)
			return Promise.reject(rawErr);

		original._retry = true;
		let refused = String(original.headers.get('Authorization') ?? '').replace('Bearer ', '');
		// Somebody else can log in while a request is on its way: a refusal ends only
		// the login that the request belongs to
		const sender = ownerOf(refused);
		const ofAnother = (token: string | null): boolean =>
			sender !== null && token !== null && ownerOf(token) !== sender;
		if (ofAnother(localStorage.getItem('access_token'))) return Promise.reject(rawErr);
		for (let i = 0; i < NEW_TOKENS_TO_TRY && localStorage.getItem('refresh_token'); i++) {
			let access: string | null;
			try {
				access = await renewAccess(refused, askNewTokens);
			} catch {
				// Only a refusal ends the session, not a bad network or a busy server
				return Promise.reject(rawErr);
			}
			if (access === null) break;
			if (ofAnother(access)) return Promise.reject(rawErr);
			try {
				return await http(original);
			} catch (err) {
				if (!axios.isAxiosError(err) || err.response?.status !== 401) throw err;
				refused = access;
			}
		}
		const now = localStorage.getItem('access_token');
		// On a page for logging in, no login means that the next one is about to begin
		const between = now === null && window.location.href.includes(resolve('auth/'));
		if (between || opensAgain || ofAnother(now)) return Promise.reject(rawErr);
		await loseSession();
		if (!opensAgain) leaveWithoutLogin(refused !== '');
		return Promise.reject(rawErr);
	}
);

/**
 * Send something new. When the network or the server is away it goes into the
 * outbox, and the caller gets WaitsInOutbox: do not offer to send it again.
 */
async function createOrWait<T>(
	kind: Waiting['kind'],
	url: string,
	form: FormData
): Promise<AxiosResponse<T>> {
	// The server makes one thing of one id, however often it arrives
	if (!form.has('uuid')) form.append('uuid', newId());
	const wait = async (): Promise<never> => {
		await putInOutbox(kind, `${baseURL}${url}`, form);
		throw new WaitsInOutbox();
	};

	if (kind === 'recording' && !form.has('upload_id') && onMobileData() && (await waitsForWifi()))
		return wait();

	try {
		return await http.post<T>(url, form, { headers: { 'Content-Type': 'multipart/form-data' } });
	} catch (err) {
		// A file that was sent in parts has its own way to go on
		if (!axios.isAxiosError(err) || form.has('upload_id')) throw err;
		if (err.response && !comesBack(err.response.status)) throw err;
		return wait();
	}
}

// ── Auth ──────────────────────────────────────────────────────────────────────

export const ME = '/auth/users/me/';

export const auth = {
	login: (username: string, password: string, code = '') =>
		http.post<TokenPair>('/auth/jwt/create/', { username, password, ...(code && { code }) }),

	// auth.refresh removed — token refresh is handled by the 401 interceptor above.

	me: () => http.get<Me>(ME),

	register: (payload: {
		username: string;
		password: string;
		email: string;
		first_name: string;
		last_name: string;
	}) => http.post<User>('/auth/users/', payload),

	/** A new email address needs current_password. */
	updateMe: (
		payload: Partial<Pick<Me, 'first_name' | 'last_name' | 'email'>> & { current_password?: string }
	) => http.patch<Me>('/auth/users/me/', payload),

	setUsername: (username: string, currentPassword: string) =>
		http.post<void>('/auth/users/set_username/', {
			username,
			current_password: currentPassword
		}),

	/** Ends every session, this one too. Log in again afterwards. */
	setPassword: (newPassword: string, currentPassword: string) =>
		http.post<void>('/auth/users/set_password/', {
			new_password: newPassword,
			current_password: currentPassword
		}),

	deleteMe: (currentPassword: string) =>
		http.delete<void>('/auth/users/me/', { data: { current_password: currentPassword } }),

	requestPasswordReset: (email: string) =>
		http.post<void>('/auth/users/reset_password/', { email }),

	confirmPasswordReset: (uid: string, token: string, newPassword: string) =>
		http.post<void>('/auth/users/reset_password_confirm/', {
			uid,
			token,
			new_password: newPassword
		})
};

export const users = {
	search: (search: string) =>
		http.get<PaginatedResponse<User>>('/api/v1/users/search/', { params: { search } })
};

/** Log in and keep the tokens for the next requests and the service worker. */
export const startSession = async (username: string, password: string, code = ''): Promise<Me> =>
	begin((await auth.login(username, password, code)).data);

/** The password was right, and the account also wants the code of the phone */
export const needsCode = (err: unknown): boolean =>
	isAxiosError(err) && (err.response?.data as { needs?: string } | undefined)?.needs === 'code';

export const startCardSession = async (secret: string): Promise<Me> =>
	begin((await http.post<TokenPair>('/api/v1/card-login/', { secret })).data);

async function begin(tokens: TokenPair): Promise<Me> {
	localStorage.setItem('access_token', tokens.access);
	localStorage.setItem('refresh_token', tokens.refresh);
	await saveTokens(tokens.access, tokens.refresh);
	// Somebody else may have been here, and did not log out. After the new
	// login is stored: the service worker saves no late answer for them from then on.
	await forgetAnswers();
	await eraseKeptOfOthers(ownerOf(tokens.access));
	if (canKeep()) await caches.delete(OWNERLESS_CACHE);
	return (await auth.me()).data;
}

/** The first message the server gave for a field, or null. */
export function fieldError(err: unknown, field: string): string | null {
	if (!axios.isAxiosError(err)) return null;
	const data = err.response?.data as Record<string, unknown> | undefined;
	const value = data?.[field];
	const first: unknown = Array.isArray(value) ? value[0] : value;
	return typeof first === 'string' ? first : null;
}

// ── Groups ────────────────────────────────────────────────────────────────────

/** A file that is sent in parts; see upload-parts.ts */
export const uploads = {
	start: (about: { name: string; content_type: string; size: number }) =>
		http.post<PartialUpload>('/api/v1/uploads/', about),

	get: (id: string) => http.get<PartialUpload>(`/api/v1/uploads/${id}/`),

	/** onsent gets the share of this part, from 0 to 1 */
	sendPart: (
		id: string,
		number: number,
		part: Blob,
		signal: AbortSignal,
		onsent: (share: number) => void
	) =>
		http.put<void>(`/api/v1/uploads/${id}/${number}/`, part, {
			headers: { 'Content-Type': 'application/octet-stream' },
			signal,
			onUploadProgress: (event) => onsent(event.progress ?? 0)
		})
};

export const invites = {
	get: (token: string) => http.get<Invitation>(`/api/v1/invite/${encodeURIComponent(token)}/`),

	join: (token: string) =>
		http.post<{ group: number }>(`/api/v1/invite/${encodeURIComponent(token)}/`)
};

export interface ActivityItem {
	id: number;
	/** Empty for a guest */
	who: string;
	did: 'added' | 'changed' | 'removed' | 'restored';
	kind: 'recording' | 'note' | 'person' | 'collection' | 'thing' | 'to_do';
	name: string;
	recording: string | null;
	at: string;
}

/** Empty: this person did not ask yet */
export type AskState = '' | 'waiting' | 'no';

export interface AskRequest {
	id: number;
	who: string;
	full_name: string;
	hello: string | null;
	words: string;
	group: number;
	group_name: string;
	created_at: string;
}

/** A place in a private collection; see common/asks.py */
export const asks = {
	state: (group: number) => http.get<{ state: AskState }>(`/api/v1/group/${group}/ask/`),
	ask: (group: number, words: string) =>
		http.post<{ state: AskState }>(`/api/v1/group/${group}/ask/`, { words }),
	list: () => http.get<AskRequest[]>('/api/v1/join-requests/'),
	answer: (id: number, answer: 'no' | InviteRole) =>
		http.post<void>(`/api/v1/join-requests/${id}/`, { answer })
};

export interface GuestLink {
	token: string;
	/** How many people can still use it */
	left: number;
	expires_at: string;
	/** The same link in the chats that this archive is connected to */
	chats: { telegram?: string; whatsapp?: string };
}

type GuestLinkAnswer = { link: GuestLink | null };

/** Recording without an account; see archive/guests.py */
export const guests = {
	link: (group: number) => http.get<GuestLinkAnswer>(`/api/v1/group/${group}/guest-link/`),
	makeLink: (group: number, people: 1 | 30) =>
		http.post<GuestLinkAnswer>(`/api/v1/group/${group}/guest-link/`, { people }),
	stopLink: (group: number) => http.delete<GuestLinkAnswer>(`/api/v1/group/${group}/guest-link/`),
	open: (token: string) =>
		http.get<{ group_name: string }>(`/api/v1/guest/${encodeURIComponent(token)}/`),
	send: (token: string, form: FormData) =>
		http.post<{ undo: string }>(`/api/v1/guest/${encodeURIComponent(token)}/`, form),
	undo: (undo: string) => http.post<void>('/api/v1/guest/undo/', { undo })
};

export interface CardState {
	exists: boolean;
	created_at: string | null;
	used_at: string | null;
}

/** What only the person has: their hello and their card */
const SECOND_STEP = '/api/v1/me/second-step/';

export const me = {
	hello: () => http.get<{ url: string }>('/api/v1/me/hello/'),
	setHello: (file: File) => {
		const form = new FormData();
		form.append('hello', file);
		return http.post<{ url: string }>('/api/v1/me/hello/', form);
	},
	removeHello: () => http.delete<void>('/api/v1/me/hello/'),
	card: () => http.get<CardState>('/api/v1/me/card/'),
	makeCard: (password: string) => http.post<{ secret: string }>('/api/v1/me/card/', { password }),
	stopCard: () => http.delete<void>('/api/v1/me/card/')
};

/** A code from the phone after the password. See users/second_step.py. */
export const secondStep = {
	isOn: () => http.get<{ on: boolean }>(SECOND_STEP),
	begin: (password: string) =>
		http.post<{ secret: string; address: string }>(SECOND_STEP, { password }),
	/** The first right code turns it on. The answer has the spare codes, only once. */
	turnOn: (code: string) => http.put<{ spare: string[] }>(SECOND_STEP, { code }),
	turnOff: (password: string, code: string) =>
		http.delete<void>(SECOND_STEP, { data: { password, code } })
};

/** One sentence of the screens, as a speaker of the language says it */
export interface OwnSentence {
	key: string;
	english: string;
	text: string;
}

export const ownWords = {
	languages: () => http.get<{ language: string; count: number }[]>('/api/v1/own-words/'),
	of: (language: string) =>
		http.get<OwnSentence[]>(`/api/v1/own-words/${encodeURIComponent(language)}/`),
	save: (language: string, sentence: OwnSentence) =>
		http.put<OwnSentence>(`/api/v1/own-words/${encodeURIComponent(language)}/`, sentence)
};

interface NumbersToken {
	token: string | null;
}

/** For an organisation that helps archives; see numbers.py */
export const numbers = {
	link: () => http.get<NumbersToken>('/api/v1/numbers-link/'),
	/** The link of before stops */
	makeLink: () => http.post<NumbersToken>('/api/v1/numbers-link/'),
	stopLink: () => http.delete<NumbersToken>('/api/v1/numbers-link/'),
	of: (token: string) => http.get<ArchiveNumbers>(`/api/v1/numbers/${encodeURIComponent(token)}/`),
	/** The address of this server; empty when it is the address of the page */
	server: () => ensureBaseUrl().then(() => baseURL),
	helped: () => http.get<{ id: number; link: string }[]>('/api/v1/helped-archives/'),
	help: (link: string) =>
		http.post<{ id: number; link: string }>('/api/v1/helped-archives/', { link }),
	stopHelp: (id: number) => http.delete<void>(`/api/v1/helped-archives/${id}/`)
};

export const groups = {
	activity: (id: number, before?: number) =>
		http.get<{ items: ActivityItem[]; more: boolean }>(`/api/v1/group/${id}/activity/`, {
			params: before ? { before } : {}
		}),

	/** The spoken hello of each member who has one; only for members */
	hellos: (id: number) => http.get<Record<string, string>>(`/api/v1/group/${id}/hellos/`),

	tagGraph: (id: number) => http.get<TagGraph>(`/api/v1/group/taggraph/${id}/`),

	/** membership: 'joined' → collections the user belongs to;
	 *  'available' (default) → public collections they can still join. */
	list: (params?: { page?: number; membership?: 'joined' | 'available' }) =>
		http.get<PaginatedResponse<GroupInList>>('/api/v1/group/', { params }),

	get: (id: number) => http.get<Group>(`/api/v1/group/${id}/`),

	create: (payload: Partial<Group>) => http.post<Group>('/api/v1/group/', payload),

	update: (id: number, payload: Partial<Group>) =>
		http.patch<Group>(`/api/v1/group/${id}/`, payload),

	/** Closes it now. The server erases it at delete_at. */
	delete: (id: number) => http.delete<Group>(`/api/v1/group/${id}/`),

	speakers: (id: number) => http.get<Speaker[]>(`/api/v1/group/${id}/speakers/`),

	changeMany: (id: number, recordings: string[], changes: SameForMany) =>
		http.post<{ changed: number }>(`/api/v1/group/${id}/change-many/`, { recordings, ...changes }),

	years: (id: number) => http.get<Year[]>(`/api/v1/group/${id}/years/`),

	table: (id: number) => http.get<Blob>(`/api/v1/group/${id}/table/`, { responseType: 'blob' }),

	sendTable: (id: number, file: File, store: boolean) => {
		const form = new FormData();
		form.append('file', file);
		form.append('store', String(store));

		return http.post<TableAnswer>(`/api/v1/group/${id}/table/`, form, {
			headers: { 'Content-Type': 'multipart/form-data' }
		});
	},
	mergeTags: (id: number, tags: number[], name: string) =>
		http.post<void>(`/api/v1/group/${id}/merge-tags/`, { tags, name }),
	/** An empty picture takes it away */
	setTagPicture: (id: number, tag: number, picture: string) =>
		http.put<Group>(`/api/v1/group/${id}/tag-picture/`, { tag, picture }),

	map: (id: number) => http.get<OwnMap>(`/api/v1/group/${id}/map/`),
	setMap: (id: number, picture: File) => {
		const form = new FormData();
		form.append('picture', picture);
		return http.put<OwnMap>(`/api/v1/group/${id}/map/`, form, {
			headers: { 'Content-Type': 'multipart/form-data' }
		});
	},
	removeMap: (id: number) => http.delete<OwnMap>(`/api/v1/group/${id}/map/`),

	setMark: (id: number, mark: GroupMark) => http.put<Group>(`/api/v1/group/${id}/mark/`, mark),

	join: (id: number) => http.post<Group>(`/api/v1/group/${id}/join/`),

	/** The link that lets people join; only for keepers */
	invite: (id: number) => http.get<{ invite: Invite | null }>(`/api/v1/group/${id}/invite/`),

	/** A new link; the old one stops */
	makeInvite: (id: number, role: InviteRole) =>
		http.post<{ invite: Invite | null }>(`/api/v1/group/${id}/invite/`, { role }),

	stopInvite: (id: number) => http.delete<{ invite: Invite | null }>(`/api/v1/group/${id}/invite/`),

	addUser: (id: number, user: string) => http.put<Group>(`/api/v1/group/add_user/${id}/`, { user }),

	setRole: (id: number, user: string, role: Role) =>
		http.put<Group>(`/api/v1/group/set_role/${id}/`, { user, role }),

	/** Also how a person leaves: pass their own id. */
	removeUser: (id: number, user: string) =>
		http.put<Group>(`/api/v1/group/remove_user/${id}/`, { user }),

	addQuestion: (
		id: number,
		payload: {
			question: string;
			type: QuestionType;
			mandatory: boolean;
			add_default_value?: boolean;
			default_value?: string;
		}
	) => http.put<Group>(`/api/v1/group/add_question/${id}/`, payload),

	updateQuestion: (id: number, questionId: number, question: string) =>
		http.put<Group>(`/api/v1/group/update_question/${id}/`, { question_id: questionId, question }),

	removeQuestion: (id: number, questionId: number, removeAnswers: boolean) =>
		http.put<Group>(`/api/v1/group/remove_question/${id}/`, {
			question_id: questionId,
			remove_existing_data: removeAnswers
		})
};

// ── Archive (media) ───────────────────────────────────────────────────────────

/** Why the server cannot fetch a link; see archive/from_link.py */
const LINK_PROBLEMS = [
	'no_recording',
	'unreachable',
	'not_public',
	'no_address',
	'too_large'
] as const;
export type LinkProblem = (typeof LINK_PROBLEMS)[number];

export function linkProblem(err: unknown): LinkProblem | undefined {
	const code = axios.isAxiosError<{ code?: string }>(err) ? err.response?.data.code : undefined;
	return LINK_PROBLEMS.find((p) => p === code);
}

/** In percent of the picture; in a video from "start" to "end", or the whole time */
export interface HiddenArea extends Record<'x' | 'y' | 'w' | 'h', number> {
	start?: number;
	end?: number;
}

/** How a person can put a list of recordings in order */
export type ListOrder = 'newest' | 'oldest' | 'ascending' | 'descending';

export const archive = {
	/**
	 * List media — backend filters by searchFrom/searchCollections, not by group id directly.
	 * For a specific group: { searchFrom: 'selected_collections', searchCollections: String(groupId) }
	 */
	list: (params?: {
		search?: string;
		searchWhere?: 'name' | 'description' | 'tags';
		searchFrom?: 'all_collections' | 'my_collections' | 'public' | 'selected_collections';
		searchCollections?: string; // comma-separated group IDs
		mediaType?: 'audio' | 'video' | 'image';
		/** The whole name of a speaker, or of a tag */
		speaker?: string;
		language?: string;
		tag?: string;
		favourite?: 1;
		year?: string;
		/** Without it, the oldest come first */
		order?: 'newest';
		page?: number;
		page_size?: number;
	}) => http.get<PaginatedResponse<MediaStore>>('/api/v1/archive/', { params }),

	get: (uuid: string) => http.get<MediaStore>(`/api/v1/archive/${uuid}/`),

	create: (formData: FormData) =>
		createOrWait<MediaCreateResponse>('recording', '/api/v1/archive/', formData),

	update: (uuid: string, formData: FormData) =>
		http.patch<MediaStore>(`/api/v1/archive/${uuid}/`, formData, {
			headers: { 'Content-Type': 'multipart/form-data' }
		}),

	/** Moves it to the bin, with its notes */
	delete: (uuid: string) => http.delete<void>(`/api/v1/archive/${uuid}/`),

	restore: (uuid: string) => http.post<MediaStore>(`/api/v1/archive/${uuid}/restore/`),

	/** From each of these seconds on, this person speaks */
	setTurns: (uuid: string, turns: Chapter[]) =>
		http.put<MediaStore>(`/api/v1/archive/${uuid}/turns/`, { turns }),

	setChapters: (uuid: string, chapters: Chapter[]) =>
		http.put<MediaStore>(`/api/v1/archive/${uuid}/chapters/`, { chapters }),

	cleanSound: (uuid: string) =>
		http.post<{ job_id: string }>(`/api/v1/archive/${uuid}/clean-sound/`),

	removeCleanSound: (uuid: string) => http.delete<void>(`/api/v1/archive/${uuid}/clean-sound/`),

	/** The answer has the uuid of the new recording; it is there when the job is complete */
	hideVoice: (uuid: string, name: string, closeOriginal: boolean) =>
		http.post<{ job_id: string; uuid: string }>(`/api/v1/archive/${uuid}/hide-voice/`, {
			name,
			close_original: closeOriginal
		}),

	setPlace: (uuid: string, place: Place) =>
		http.put<MediaStore>(`/api/v1/archive/${uuid}/place/`, place),

	hideFaces: (uuid: string, name: string, closeOriginal: boolean, areas: HiddenArea[]) =>
		http.post<{ job_id: string; uuid: string }>(`/api/v1/archive/${uuid}/hide-faces/`, {
			name,
			close_original: closeOriginal,
			areas
		}),

	clip: (uuid: string, start: number, seconds: number) =>
		http.post<Blob>(`/api/v1/archive/${uuid}/clip/`, { start, seconds }, { responseType: 'blob' }),

	words: (uuid: string) => http.get<SpokenLine[]>(`/api/v1/archive/${uuid}/words/`),

	/** Only this line, so that the lines that others corrected meanwhile stay */
	changeLine: (uuid: string, was: SpokenLine | null, line: SpokenLine | null) =>
		http.patch<SpokenLine[]>(`/api/v1/archive/${uuid}/words/`, { was, line }),

	/** A file replaces everything that is there */
	setWords: (uuid: string, words: File) => {
		const form = new FormData();
		form.append('file', words);
		return http.put<SpokenLine[]>(`/api/v1/archive/${uuid}/words/`, form, {
			headers: { 'Content-Type': 'multipart/form-data' }
		});
	},

	similar: (uuid: string) => http.get<MediaStore[]>(`/api/v1/archive/${uuid}/similar/`),

	/** The recording has this uuid when the job is complete */
	fromLink: (url: string, group: number, name: string) =>
		http.post<{ job_id: string; uuid: string }>('/api/v1/from-link/', { url, group, name }),

	proof: (uuid: string) => http.get<{ proof: FileProof | null }>(`/api/v1/archive/${uuid}/proof/`),

	setCover: (uuid: string, photo: File) => {
		const form = new FormData();
		form.append('cover', photo);
		return http.post<MediaStore>(`/api/v1/archive/${uuid}/cover/`, form, {
			headers: { 'Content-Type': 'multipart/form-data' }
		});
	},

	removeCover: (uuid: string) => http.delete<void>(`/api/v1/archive/${uuid}/cover/`),

	/** Only for those who may change the recording: it can hold a name */
	consent: (uuid: string) => http.get<{ url: string }>(`/api/v1/archive/${uuid}/consent/`),

	giveConsent: (uuid: string, voice: File) => {
		const form = new FormData();
		form.append('consent', voice);
		return http.post<MediaStore>(`/api/v1/archive/${uuid}/consent/`, form, {
			headers: { 'Content-Type': 'multipart/form-data' }
		});
	},

	removeConsent: (uuid: string) => http.delete<void>(`/api/v1/archive/${uuid}/consent/`),

	/** Try a failed conversion again */
	convert: (uuid: string) =>
		http.post<MediaStore & { job_id: string | null }>(`/api/v1/archive/${uuid}/convert/`),

	addTag: (uuid: string, tagName: string) =>
		http.put<MediaStore>(`/api/v1/archive/add_tag/${uuid}/`, { tags: [tagName] }),

	removeTag: (uuid: string, tagId: number) =>
		http.put<MediaStore>(`/api/v1/archive/remove_tag/${uuid}/`, { tags: [tagId] }),

	copy: (
		uuid: string,
		payload: {
			from_group: number;
			to_group: number;
			copy_tags: boolean;
			copy_annotations: boolean;
		}
	) => http.put<MediaStore>(`/api/v1/archive/copy/${uuid}/`, payload)
};

// ── Annotations ───────────────────────────────────────────────────────────────

export const annotations = {
	list: (params?: {
		group?: number;
		search?: string;
		searchWhere?: string;
		searchFrom?: string;
		page?: number;
	}) => http.get<PaginatedResponse<Annotation>>('/api/v1/annotate/', { params }),

	/**
	 * Fetch all annotations for a media item.
	 * Backend: AnnotationByMediaRetreiveSet registered at annotate/search, lookup_field=uuid.
	 * Returns a list (not paginated — the view uses many=True directly).
	 */
	byMedia: (mediaUuid: string) => http.get<Annotation[]>(`/api/v1/annotate/search/${mediaUuid}/`),

	get: (uuid: string) => http.get<Annotation>(`/api/v1/annotate/${uuid}/`),

	create: (formData: FormData) => createOrWait<Annotation>('note', '/api/v1/annotate/', formData),

	update: (uuid: string, formData: FormData) =>
		http.patch<Annotation>(`/api/v1/annotate/${uuid}/`, formData, {
			headers: { 'Content-Type': 'multipart/form-data' }
		}),

	/** Moves it to the bin */
	delete: (uuid: string) => http.delete<void>(`/api/v1/annotate/${uuid}/`),

	restore: (uuid: string) => http.post<Annotation>(`/api/v1/annotate/${uuid}/restore/`),

	/** A spoken note becomes a recording of its own */
	toRecording: (uuid: string, name: string, description: string) =>
		http.post<{ uuid: string; group: number }>(`/api/v1/annotate/${uuid}/to-recording/`, {
			name,
			description
		}),

	addTag: (uuid: string, tagName: string) =>
		http.put<Annotation>(`/api/v1/annotate/add_tag/${uuid}/`, { tags: [tagName] }),

	removeTag: (uuid: string, tagId: number) =>
		http.put<Annotation>(`/api/v1/annotate/remove_tag/${uuid}/`, { tags: [tagId] })
};

// ── What waits for a person ───────────────────────────────────────────────────

export interface NewsItem {
	uuid: string;
	recording: string;
	recording_name: string;
	group: number;
	who: string;
	kind: AnnotationType;
	text: string;
	is_reply: boolean;
	is_new: boolean;
	created_at: string;
}

export interface News {
	/** The time of this list; send it back when the person has seen the list */
	at: string;
	new: number;
	/** Speakers who wait for an answer of this keeper */
	take_back: number;
	/** People who want to come into a private collection of this keeper */
	asks: number;
	/** What guests recorded and nobody opened yet */
	guests: { uuid: string; name: string; who: string; group: number }[];
	/** Corrections that wait for a yes or a no of this person */
	changes: number;
	/** Percent, only for an administrator and only when it is too little */
	disk_free: number | null;
	/** What the person's collections want to know */
	questions: NewsItem[];
	items: NewsItem[];
}

export const news = {
	/** Only what waits; an older server sends the whole list, which has the same fields */
	count: () => http.get<Omit<News, 'at' | 'questions' | 'items'>>('/api/v1/news/?count'),
	get: () => http.get<News>('/api/v1/news/'),
	seen: (at: string) => http.post<void>('/api/v1/news/', { seen: at })
};

export type ReactionKind = 'heart' | 'question' | 'star';

export interface Reaction {
	id: number;
	kind: ReactionKind;
	/** Seconds from the start */
	at: number;
	mine: boolean;
}

export const reactions = {
	list: (recording: string) => http.get<Reaction[]>(`/api/v1/archive/${recording}/reactions/`),
	add: (recording: string, kind: ReactionKind, at: number) =>
		http.post<Reaction>(`/api/v1/archive/${recording}/reactions/`, { kind, at }),
	remove: (id: number) => http.delete<void>(`/api/v1/reactions/${id}/`)
};

export interface NoteChange {
	uuid: string;
	who: string;
	/** The words of the note today */
	now: string;
	text: string;
	decision: '' | 'accepted' | 'declined';
	recording: string;
	recording_name: string;
	group: number;
}

export const noteChanges = {
	propose: (note: string, text: string) =>
		http.post<void>(`/api/v1/annotate/${note}/change/`, { text }),
	list: () => http.get<{ waiting: NoteChange[]; decided: NoteChange[] }>('/api/v1/note-changes/'),
	decide: (uuid: string, accept: boolean) =>
		http.post<void>(`/api/v1/note-changes/${uuid}/`, { accept })
};

/** What can be said about many recordings at once; what is absent stays as it is */
export type SameForMany = Partial<
	Record<'speaker' | 'language' | 'happened' | 'place' | 'licence' | 'tag', string>
>;

/** What is spoken in the recordings that this person may read */
export const languages = (group?: number) =>
	http.get<Speaker[]>('/api/v1/languages/', { params: group ? { group } : {} });

export interface Year {
	year: string;
	count: number;
}

export interface SavedSearch {
	id: number;
	name: string;
	/** The part of the address of /search after the question mark */
	query: string;
}

export const savedSearches = {
	list: () => http.get<SavedSearch[]>('/api/v1/saved-searches/'),
	save: (name: string, query: string) =>
		http.post<SavedSearch>('/api/v1/saved-searches/', { name, query }),
	remove: (id: number) => http.delete<void>(`/api/v1/saved-searches/${id}/`)
};

// ── Things and to-dos of a collection ─────────────────────────────────────────

export type ThingKind = 'word' | 'object' | 'recipe';

export interface ShortThing {
	uuid: string;
	kind: ThingKind;
	name: string;
	/** The meaning of a word, the story of an object, or what a recipe needs */
	text: string;
	picture: string;
	voice: string;
	is_public: boolean;
	group: number;
}

export interface ThingStep {
	id: number;
	text: string;
	picture: string;
	voice: string;
}

export interface Thing extends ShortThing {
	group_name: string;
	may_change: boolean;
	recordings: MediaStore[];
	steps: ThingStep[];
}

/** An empty text takes a file away; what is undefined stays as it is */
export type Fields = Record<string, string | boolean | number | File | null | undefined>;

function formOf(fields: Fields): FormData {
	const form = new FormData();
	for (const [name, value] of Object.entries(fields))
		if (value !== undefined) form.append(name, value instanceof File ? value : String(value ?? ''));
	return form;
}
const asForm = { headers: { 'Content-Type': 'multipart/form-data' } };

/** How much is in each part of a collection */
export interface PartCounts {
	things: number;
	to_do: number;
	open: number;
}

export const things = {
	parts: (group: number) => http.get<PartCounts>(`/api/v1/group/${group}/parts/`),
	list: (group: number, find: { kind?: ThingKind; search?: string } = {}) =>
		http.get<ShortThing[]>(`/api/v1/group/${group}/things/`, { params: find }),
	ofRecording: (recording: string) =>
		http.get<ShortThing[]>(`/api/v1/archive/${recording}/things/`),
	get: (uuid: string) => http.get<Thing>(`/api/v1/things/${uuid}/`),
	create: (group: number, fields: Fields) =>
		http.post<Thing>(`/api/v1/group/${group}/things/`, formOf(fields), asForm),
	change: (uuid: string, fields: Fields) =>
		http.patch<Thing>(`/api/v1/things/${uuid}/`, formOf(fields), asForm),
	setRecordings: (uuid: string, recordings: string[]) =>
		http.patch<Thing>(`/api/v1/things/${uuid}/`, { recordings }),
	remove: (uuid: string) => http.delete<void>(`/api/v1/things/${uuid}/`),
	restore: (uuid: string) => http.post<Thing>(`/api/v1/things/${uuid}/restore/`),
	addStep: (uuid: string, fields: Fields) =>
		http.post<Thing>(`/api/v1/things/${uuid}/steps/`, formOf(fields), asForm),
	changeStep: (uuid: string, step: number, fields: Fields) =>
		http.patch<Thing>(`/api/v1/things/${uuid}/steps/${step}/`, formOf(fields), asForm),
	removeStep: (uuid: string, step: number) =>
		http.delete<Thing>(`/api/v1/things/${uuid}/steps/${step}/`),
	orderSteps: (uuid: string, order: number[]) =>
		http.put<Thing>(`/api/v1/things/${uuid}/steps/`, { order })
};

export type ToDoKind = 'promise' | 'problem';

export interface ToDo {
	uuid: string;
	kind: ToDoKind;
	text: string;
	who: string;
	/** 2027-01-31, or null when nobody named a day */
	due: string | null;
	place: string;
	picture: string;
	voice: string;
	is_public: boolean;
	/** Where it was said; null also when this person may not hear it */
	recording: string | null;
	recording_name: string;
	at: number | null;
	created_at: string;
	by: string;
	done_at: string | null;
	done_by: string;
	done_text: string;
	done_picture: string;
	may_change: boolean;
}

export const toDos = {
	list: (group: number, recording?: string) =>
		http.get<ToDo[]>(`/api/v1/group/${group}/to-do/`, { params: recording ? { recording } : {} }),
	create: (group: number, fields: Fields) =>
		http.post<ToDo>(`/api/v1/group/${group}/to-do/`, formOf(fields), asForm),
	remove: (uuid: string) => http.delete<void>(`/api/v1/to-do/${uuid}/`),
	restore: (uuid: string) => http.post<ToDo>(`/api/v1/to-do/${uuid}/restore/`),
	done: (uuid: string, fields: Fields) =>
		http.post<ToDo>(`/api/v1/to-do/${uuid}/done/`, formOf(fields), asForm),
	notDone: (uuid: string) => http.delete<ToDo>(`/api/v1/to-do/${uuid}/done/`)
};

export interface ShortList {
	uuid: string;
	name: string;
	is_shared: boolean;
	count: number;
}

export interface PlayList extends ShortList {
	mine: boolean;
	/** The name of its owner */
	by: string;
	/** Only those that this person may hear */
	recordings: MediaStore[];
	/** Empty when there is none, and for others than the owner */
	greeting: string;
	programme: string;
}

/** Recordings in an order that one person chose */
export const playLists = {
	mine: () => http.get<ShortList[]>('/api/v1/lists/'),
	get: (uuid: string) => http.get<PlayList>(`/api/v1/lists/${uuid}/`),
	create: (name: string, recordings: string[] = []) =>
		http.post<PlayList>('/api/v1/lists/', { name, recordings }),
	change: (uuid: string, changes: { name?: string; is_shared?: boolean }) =>
		http.patch<PlayList>(`/api/v1/lists/${uuid}/`, changes),
	/** These and no others. The page has the recordings already, so they do not come again */
	order: (uuid: string, recordings: string[]) =>
		http.patch<ShortList>(
			`/api/v1/lists/${uuid}/`,
			{ recordings },
			{ params: { answer: 'short' } }
		),
	add: (uuid: string, recordings: string[]) =>
		http.post<ShortList>(`/api/v1/lists/${uuid}/add/`, { recordings }),
	remove: (uuid: string) => http.delete<void>(`/api/v1/lists/${uuid}/`),
	greet: (uuid: string, voice: File) => {
		const form = new FormData();
		form.append('greeting', voice);
		return http.post<PlayList>(`/api/v1/lists/${uuid}/greeting/`, form, {
			headers: { 'Content-Type': 'multipart/form-data' }
		});
	},
	removeGreeting: (uuid: string) => http.delete<PlayList>(`/api/v1/lists/${uuid}/greeting/`),
	makeProgramme: (uuid: string) => http.post<{ job_id: string }>(`/api/v1/lists/${uuid}/programme/`)
};

export type RequestKind = 'take_back' | 'problem';

/** Private: nobody else sees them. The list is archive.list({ favourite: 1 }). */
export const favourites = {
	has: (uuid: string) => http.get<{ chosen: boolean }>(`/api/v1/archive/${uuid}/favourite/`),
	add: (uuid: string) => http.put<void>(`/api/v1/archive/${uuid}/favourite/`),
	remove: (uuid: string) => http.delete<void>(`/api/v1/archive/${uuid}/favourite/`)
};

export interface TakeBackStatus {
	uuid: string;
	kind: RequestKind;
	recording_name: string;
	created_at: string;
	decision: '' | 'removed' | 'kept';
	answer: string;
	decided_at: string | null;
}

/** What a keeper reads: also who asks */
export interface TakeBackRequest extends TakeBackStatus {
	who: string;
	reason: string;
	recording: string | null;
	group: number;
	group_name: string;
}

/** What the paper of a speaker opens, also when the recording is closed */
export interface OnPaper {
	uuid: string;
	name: string;
	speaker: string;
	happened: string;
	upload: string;
	stream_url: string;
	file_extension: string;
	sound_shape: number[];
	warning: string;
	created_at: string;
	/** The name of the collection */
	place: string;
}

export const receipts = {
	make: (recording: string) => http.post<{ key: string }>(`/api/v1/archive/${recording}/receipt/`),
	withdraw: (recording: string) => http.delete<void>(`/api/v1/archive/${recording}/receipt/`),
	get: (key: string) => http.get<OnPaper>(`/api/v1/receipt/${key}/`),
	ask: (key: string, kind: RequestKind, who: string, reason: string) =>
		http.post<{ uuid: string }>(`/api/v1/receipt/${key}/`, { kind, who, reason })
};

/** A speaker asks for a recording to be taken away; they need no account */
export const takeBack = {
	ask: (recording: string, kind: RequestKind, who: string, reason: string) =>
		http.post<{ uuid: string }>(`/api/v1/archive/${recording}/take-back/`, { kind, who, reason }),
	get: (uuid: string) => http.get<TakeBackStatus>(`/api/v1/take-back/${uuid}/`),
	list: () => http.get<TakeBackRequest[]>('/api/v1/take-back/'),
	answer: (uuid: string, decision: 'removed' | 'kept', answer: string) =>
		http.post<TakeBackStatus>(`/api/v1/take-back/${uuid}/`, { decision, answer })
};

// ── Tags ──────────────────────────────────────────────────────────────────────

export const stats = {
	/** Only for administrators */
	health: () => http.get<HealthRow[]>('/api/v1/health-report/'),
	update: () => http.get<UpdateState>('/api/v1/update/'),
	/** Only a wish: a script outside of the site does it within a minute */
	wishUpdate: (wish: 'look' | 'update') => http.post<UpdateState>('/api/v1/update/', { wish }),

	groupMedia: (id: number) => http.get<DailyStat[]>(`/api/v1/groupmediastats/${id}/`),
	groupNotes: (id: number) => http.get<DailyStat[]>(`/api/v1/groupannotationstats/${id}/`),
	/** The whole site; only for administrators */
	siteMedia: () => http.get<DailyStat[]>('/api/v1/instancemediastats/'),
	siteNotes: () => http.get<DailyStat[]>('/api/v1/instanceannotationstats/'),
	sitePeople: () => http.get<DailyStat[]>('/api/v1/instanceuserstats/'),
	siteGroups: () => http.get<DailyStat[]>('/api/v1/instancegroupstats/')
};

export const tags = {
	list: () => http.get<Tag[]>('/api/v1/tags/')
};

// ── Exhibits ──────────────────────────────────────────────────────────────────

function sendVoice<T>(url: string, voice: File): Promise<AxiosResponse<T>> {
	const form = new FormData();
	form.append('story', voice);
	return http.post<T>(url, form, { headers: { 'Content-Type': 'multipart/form-data' } });
}

/** How a collection stands with the other archive */
export interface SyncState {
	/** Only in the answer that made it */
	code: string;
	door: { used_at: string | null } | null;
	partner: {
		address: string;
		worked_at: string | null;
		tried_at: string | null;
		problem: string;
		received: number;
		sent: number;
		skipped: number;
	} | null;
}

export const syncs = {
	get: (group: number) => http.get<SyncState>(`/api/v1/group/${group}/sync/`),
	makeCode: (group: number) => http.post<SyncState>(`/api/v1/group/${group}/sync/door/`),
	stopCode: (group: number) => http.delete<SyncState>(`/api/v1/group/${group}/sync/door/`),
	connect: (group: number, code: string) =>
		http.put<SyncState>(`/api/v1/group/${group}/sync/partner/`, { code }),
	now: (group: number) => http.post<{ job_id: string }>(`/api/v1/group/${group}/sync/partner/`),
	disconnect: (group: number) => http.delete<SyncState>(`/api/v1/group/${group}/sync/partner/`)
};

export const exhibits = {
	list: (params?: { group?: number; page?: number }) =>
		http.get<PaginatedResponse<Exhibit>>('/api/v1/exhibit/', { params }),

	get: (uuid: string) => http.get<Exhibit>(`/api/v1/exhibit/${uuid}/`),

	create: (payload: Partial<Exhibit>) => http.post<Exhibit>('/api/v1/exhibit/', payload),

	update: (uuid: string, payload: Partial<Exhibit>) =>
		http.patch<Exhibit>(`/api/v1/exhibit/${uuid}/`, payload),

	delete: (uuid: string) => http.delete<void>(`/api/v1/exhibit/${uuid}/`),

	setStory: (uuid: string, voice: File) =>
		sendVoice<Exhibit>(`/api/v1/exhibit/${uuid}/story/`, voice),
	removeStory: (uuid: string) => http.delete<Exhibit>(`/api/v1/exhibit/${uuid}/story/`),

	blocks: {
		setStory: (exhibitUuid: string, id: number, voice: File) =>
			sendVoice<ExhibitBlock>(`/api/v1/exhibit/${exhibitUuid}/blocks/${id}/story/`, voice),
		removeStory: (exhibitUuid: string, id: number) =>
			http.delete<ExhibitBlock>(`/api/v1/exhibit/${exhibitUuid}/blocks/${id}/story/`),
		setCaption: (exhibitUuid: string, id: number, caption: string) =>
			http.patch<ExhibitBlock>(`/api/v1/exhibit/${exhibitUuid}/blocks/${id}/`, { caption }),

		/** POST /api/v1/exhibit/<uuid>/blocks/ — append a block */
		create: (
			exhibitUuid: string,
			payload: Pick<
				ExhibitBlock,
				'block_type' | 'media_uuid' | 'annotation_uuid' | 'caption' | 'order'
			>
		) => http.post<ExhibitBlock>(`/api/v1/exhibit/${exhibitUuid}/blocks/`, payload),

		/** DELETE /api/v1/exhibit/<uuid>/blocks/<id>/ — remove a block */
		delete: (exhibitUuid: string, blockId: number) =>
			http.delete<void>(`/api/v1/exhibit/${exhibitUuid}/blocks/${blockId}/`),

		/**
		 * POST /api/v1/exhibit/<uuid>/blocks/reorder/
		 * Body: { block_ids: number[] } — ordered list of block PKs for this exhibit.
		 * Sets each block's order to its index in the supplied list.
		 */
		reorder: (exhibitUuid: string, blockIds: number[]) =>
			http.post<ExhibitBlock[]>(`/api/v1/exhibit/${exhibitUuid}/blocks/reorder/`, {
				block_ids: blockIds
			})
	}
};

// ── Events / Job status ───────────────────────────────────────────────────────

export type JobStatus = 'queued' | 'in_progress' | 'complete' | 'not_found' | 'failed';

export interface JobStatusResponse {
	job_id: string;
	status: JobStatus;
}

export const events = {
	/** GET /api/v1/events/jobs/<job_id>/ — current ARQ job status */
	jobStatus: (jobId: string) => http.get<JobStatusResponse>(`/api/v1/events/jobs/${jobId}/`)
};

// ── Media relations (replies + media-ref annotations) ─────────────────────────

export interface CreateReplyPayload {
	annotation_text: string;
	media_target?: string;
	annotation_type?: AnnotationType;
	tags?: string;
}

export const mediaRelation = {
	/** What this person may take back */
	bin: (groupId: number) => http.get<Bin>(`/api/v1/media-relation/bin/${groupId}/`),

	/** POST /api/v1/media-relation/replies/<annotation_uuid>/ — post a reply */
	createReply: (annotationUuid: string, payload: CreateReplyPayload) =>
		http.post<Annotation>(`/api/v1/media-relation/replies/${annotationUuid}/`, payload),

	/** GET /api/v1/media-relation/media-refs/<media_uuid>/ — media_ref annotations pointing at this media */
	mediaRefs: (mediaUuid: string) =>
		http.get<Annotation[]>(`/api/v1/media-relation/media-refs/${mediaUuid}/`)
};

// ── UIConfig ──────────────────────────────────────────────────────────────────

export const UICONFIG = '/api/v1/uiconfig/';

export const uiconfig = {
	get: () => http.get<UIConfig>(UICONFIG),
	patch: (payload: Partial<Omit<UIConfig, 'updated_at' | 'may_change'>>) =>
		http.patch<UIConfig>('/api/v1/uiconfig/', payload)
};

// ── Import / Export ───────────────────────────────────────────────────────────

export const importexport = {
	/** folders without an id: every collection of the person */
	requestExport: (type: ExportKind, id?: string | number) =>
		http.post<IERequest>('/api/v1/export/', { type, id }),

	remove: (requestId: string) => http.delete(`/api/v1/myierequests/${requestId}/`),

	/** The file, or the number of an upload that arrived in parts */
	requestImport: (file: File | string, scope: ImportScope) => {
		const form = new FormData();
		form.append(typeof file === 'string' ? 'upload_id' : 'upload', file);
		form.append('ie_metadata', JSON.stringify(scope));
		return http.post<IERequest>('/api/v1/import/', form, {
			headers: { 'Content-Type': 'multipart/form-data' }
		});
	},

	listRequests: () => http.get<PaginatedResponse<IERequest>>('/api/v1/myierequests/')
};

export type ShareKind = 'media' | 'exhibit';

/** A link to something public that shows a picture and a name in a chat, then opens the item. */
const outside = (path: string): string =>
	new URL(`${http.defaults.baseURL ?? ''}${path}`, window.location.origin).href;
/** A small player that other websites may show */
export const embedAddress = (uuid: string): string => outside(`/api/v1/embed/${uuid}/`);
/** For the page of the other site: a name with quotes must not end the attribute */
export function embedLine(uuid: string, name: string): string {
	const frame = document.createElement('iframe');
	frame.src = embedAddress(uuid);
	frame.title = name;
	frame.width = '100%';
	frame.height = '420';
	frame.style.border = '0';
	return frame.outerHTML;
}

export const harvestAddress = (): string => outside('/api/v1/oai/');
export const podcastAddress = (group: number): string =>
	outside(`/api/v1/group/${group}/podcast.xml`);
export const shareAddress = (kind: ShareKind, uuid: string): string =>
	new URL(`${http.defaults.baseURL ?? ''}/api/v1/share/${kind}/${uuid}/`, window.location.origin)
		.href;

export const isAxiosError = axios.isAxiosError;
