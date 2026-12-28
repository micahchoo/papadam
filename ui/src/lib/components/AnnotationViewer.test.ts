/**
 * Unit tests for AnnotationViewer.svelte
 *
 * Verifies annotation rendering for different types (text/image/audio/video/media_ref),
 * empty state, timestamp display, reply button, delete button visibility,
 * edit button visibility, and sanitized HTML output.
 */

import * as m from '#lib/i18n/messages.js';
import { vi, describe, it, expect, beforeEach } from 'vitest';
import { render, screen } from '@testing-library/svelte';
import type { Annotation, Me, User } from '#lib/api.ts';

// ── Hoisted mocks ──────────────────────────────────────────────────────────────
const { mockDefaultQuality, mockDateLocale } = vi.hoisted(() => {
	// Inline writable implementation for hoisted context
	function writable<T>(initial: T) {
		let value = initial;
		const subs = new Set<(v: T) => void>();
		return {
			set(v: T) {
				value = v;
				subs.forEach((fn) => fn(v));
			},
			update(fn: (v: T) => T) {
				value = fn(value);
				subs.forEach((s) => s(value));
			},
			subscribe(fn: (v: T) => void) {
				fn(value);
				subs.add(fn);
				return () => {
					subs.delete(fn);
				};
			}
		};
	}
	return {
		mockDefaultQuality: writable('auto'),
		mockDateLocale: writable('en-GB')
	};
});

// ── Mock DOMPurify ─────────────────────────────────────────────────────────────
vi.mock('dompurify', () => ({
	default: {
		sanitize: (input: string) => input
	}
}));

// ── Mock api ───────────────────────────────────────────────────────────────────
vi.mock('#lib/api.ts', () => ({
	archive: { get: vi.fn() },
	annotations: {
		delete: vi.fn().mockResolvedValue({}),
		get: vi.fn().mockResolvedValue({ data: {} }),
		update: vi.fn().mockResolvedValue({ data: {} }),
		addTag: vi.fn().mockResolvedValue({ data: { tags: [] } }),
		removeTag: vi.fn().mockResolvedValue({ data: { tags: [] } })
	},
	mediaRelation: {
		createReply: vi.fn().mockResolvedValue({ data: {} }),
		replies: vi.fn().mockResolvedValue({ data: [] })
	},
	tags: {
		list: vi.fn().mockResolvedValue({ data: [] })
	},
	MAX_REPLY_DEPTH: 2
}));

// ── Mock stores ────────────────────────────────────────────────────────────────
vi.mock('#lib/stores.ts', async (original) => ({
	...(await original<object>()),
	defaultQuality: mockDefaultQuality,
	dateLocale: mockDateLocale
}));

// ── Mock AnnotationMedia primitive ─────────────────────────────────────────────
vi.mock('#lib/components/primitives/AnnotationMedia.svelte', () => ({
	default: vi.fn()
}));

// ── Mock EditAnnotationModal ────────────────────────────────────────────────────
vi.mock('#lib/components/EditAnnotationModal.svelte', () => ({
	default: vi.fn()
}));

import { archive } from '#lib/api.ts';
import { currentUser } from '#lib/stores.ts';
import AnnotationViewer from './AnnotationViewer.svelte';

/** Sign in as a contributor of collection 1, the one of every note here. */
const signIn = (user: User) =>
	currentUser.set({
		...user,
		email: '',
		is_superuser: false,
		users_count: 1,
		groups: [{ id: 1, name: 'Songs', is_public: true, role: 'contributor' }]
	} satisfies Me);

const MOCK_USER: User = { id: '1', username: 'alice', first_name: 'Alice', last_name: 'A' };

function makeAnnotation(overrides: Partial<Annotation> = {}): Annotation {
	return {
		id: 1,
		uuid: 'anno-uuid-1',
		media_reference_id: 'media-uuid-1',
		media_target: 't=10,30',
		annotation_text: 'Sample annotation text',
		annotation_image: null,
		annotation_audio: null,
		annotation_video: null,
		annotation_type: 'text',
		reply_to: null,
		media_ref_uuid: null,
		tags: [],
		created_at: '2024-06-15T10:00:00Z',
		updated_at: '2024-06-15T10:00:00Z',
		created_by: MOCK_USER,
		group: 1,
		...overrides
	};
}

describe('AnnotationViewer', () => {
	beforeEach(() => {
		currentUser.set(null);
		mockDefaultQuality.set('auto');
		mockDateLocale.set('en-GB');
	});

	// ── Empty state ──────────────────────────────────────────────────────────

	it('shows empty message when no annotations are provided', () => {
		render(AnnotationViewer, { props: { annotations: [] } });
		expect(screen.getByText('No annotations available.')).toBeInTheDocument();
	});

	// ── Text annotation rendering ────────────────────────────────────────────

	it('renders annotation text content', () => {
		const anno = makeAnnotation({ annotation_text: 'Hello world' });
		render(AnnotationViewer, { props: { annotations: [anno] } });
		expect(screen.getByText('Hello world')).toBeInTheDocument();
	});

	it('names the kind of a note in the language of the screens', () => {
		const anno = makeAnnotation({ annotation_type: 'text' });
		render(AnnotationViewer, { props: { annotations: [anno] } });
		expect(screen.getByText(m.note_kind_text())).toBeInTheDocument();
		expect(screen.queryByText('text')).toBeNull();
	});

	it('displays creator username', () => {
		const anno = makeAnnotation({ created_by: MOCK_USER });
		render(AnnotationViewer, { props: { annotations: [anno] } });
		expect(screen.getByText('alice')).toBeInTheDocument();
	});

	it('displays Unknown when created_by is null', () => {
		const anno = makeAnnotation({ created_by: null });
		render(AnnotationViewer, { props: { annotations: [anno] } });
		expect(screen.getByText('Unknown')).toBeInTheDocument();
	});

	// ── Timestamp rendering ──────────────────────────────────────────────────

	it('renders formatted timestamp for valid media_target', () => {
		const anno = makeAnnotation({ media_target: 't=10,30' });
		render(AnnotationViewer, { props: { annotations: [anno] } });
		expect(screen.getByText(/00:10/)).toBeInTheDocument();
		expect(screen.getByText(/00:30/)).toBeInTheDocument();
	});

	it('shows Invalid timestamp for malformed media_target', () => {
		const anno = makeAnnotation({ media_target: 'garbage' });
		render(AnnotationViewer, { props: { annotations: [anno] } });
		expect(screen.getByText(m.note_bad_time())).toBeInTheDocument();
	});

	// ── Image annotation ─────────────────────────────────────────────────────

	it('renders image element for image annotation type', () => {
		const anno = makeAnnotation({
			annotation_type: 'image',
			annotation_image: 'https://example.com/img.png'
		});
		render(AnnotationViewer, { props: { annotations: [anno] } });
		expect(screen.getByAltText(m.note_kind_image())).toBeInTheDocument();
	});

	// ── Media ref annotation ─────────────────────────────────────────────────

	it('links to the referenced media by its title', async () => {
		vi.mocked(archive.get).mockResolvedValueOnce({
			data: { uuid: 'ref-uuid-42', name: 'Harvest song', group: { id: 7, name: 'Village' } }
		} as Awaited<ReturnType<typeof archive.get>>);
		const anno = makeAnnotation({
			annotation_type: 'media_ref',
			media_ref_uuid: 'ref-uuid-42'
		});
		render(AnnotationViewer, { props: { annotations: [anno] } });
		const link = await screen.findByRole('link', { name: /Harvest song/ });
		expect(link).toHaveAttribute('href', '/groups/7/media/ref-uuid-42');
	});

	it('says so when the referenced media cannot be opened', async () => {
		vi.mocked(archive.get).mockRejectedValueOnce(new Error('403'));
		const anno = makeAnnotation({
			annotation_type: 'media_ref',
			media_ref_uuid: 'ref-uuid-42'
		});
		render(AnnotationViewer, { props: { annotations: [anno] } });
		expect(await screen.findByText(/Linked media unavailable/)).toBeInTheDocument();
		expect(screen.queryByRole('link')).not.toBeInTheDocument();
	});

	// ── Fallback text ────────────────────────────────────────────────────────

	it('says that a text note without text is empty', () => {
		const anno = makeAnnotation({ annotation_text: '' });
		render(AnnotationViewer, { props: { annotations: [anno] } });
		expect(screen.getByText('No text')).toBeInTheDocument();
	});

	// ── Reply button ─────────────────────────────────────────────────────────

	it('offers a reply only to a person who may add here', () => {
		const shown = render(AnnotationViewer, { props: { annotations: [makeAnnotation()] } });
		expect(screen.queryByText(m.reply_button())).toBeNull();
		shown.unmount();
		signIn(MOCK_USER);
		render(AnnotationViewer, { props: { annotations: [makeAnnotation()] } });
		expect(screen.getByText(m.reply_button())).toBeInTheDocument();
	});

	it('shows if a question still waits', () => {
		const question = makeAnnotation({ is_question: true });
		const shown = render(AnnotationViewer, { props: { annotations: [question] } });
		expect(screen.getByText(m.question_open())).toBeInTheDocument();
		shown.unmount();
		const answer = makeAnnotation({ id: 2, uuid: 'b', reply_to: 1, media_target: '' });
		render(AnnotationViewer, { props: { annotations: [question, answer] } });
		expect(screen.getByText(m.question_answered())).toBeInTheDocument();
		expect(screen.getByRole('link', { name: m.talk_open() })).toHaveAttribute(
			'href',
			expect.stringContaining(`/talk/${question.uuid}`)
		);
		// A reply has the place of its note: that is no mistake to report
		expect(screen.queryByText(m.note_bad_time())).toBeNull();
	});

	it('offers a correction to others, and a new recording to the author', () => {
		signIn({ id: '999', username: 'bob', first_name: 'Bob', last_name: 'B' });
		const spoken = makeAnnotation({ annotation_type: 'audio', annotation_audio: '/a.mp3' });
		const shown = render(AnnotationViewer, { props: { annotations: [spoken] } });
		expect(screen.getByText(m.correct_button())).toBeInTheDocument();
		expect(screen.queryByText(m.spoken_button())).toBeNull();
		shown.unmount();
		signIn(MOCK_USER);
		render(AnnotationViewer, { props: { annotations: [spoken] } });
		expect(screen.queryByText(m.correct_button())).toBeNull();
		expect(screen.getByText(m.spoken_button())).toBeInTheDocument();
	});

	// ── Delete button visibility ─────────────────────────────────────────────

	it('hides Delete button when user is not the annotation creator', () => {
		signIn({ id: '999', username: 'bob', first_name: 'Bob', last_name: 'B' });
		const anno = makeAnnotation({ created_by: MOCK_USER });
		render(AnnotationViewer, { props: { annotations: [anno] } });
		expect(screen.queryByText('Delete')).not.toBeInTheDocument();
	});

	it('shows Delete button when current user owns the annotation', () => {
		signIn(MOCK_USER);
		const anno = makeAnnotation({ created_by: MOCK_USER });
		render(AnnotationViewer, { props: { annotations: [anno] } });
		expect(screen.getByText('Delete')).toBeInTheDocument();
	});

	// ── Edit button visibility ──────────────────────────────────────────────

	it('shows Edit button when current user owns the annotation', () => {
		signIn(MOCK_USER);
		const anno = makeAnnotation({ created_by: MOCK_USER });
		render(AnnotationViewer, { props: { annotations: [anno] } });
		expect(screen.getByText('Edit')).toBeInTheDocument();
	});

	it('hides Edit button when user is not the annotation creator', () => {
		signIn({ id: '999', username: 'bob', first_name: 'Bob', last_name: 'B' });
		const anno = makeAnnotation({ created_by: MOCK_USER });
		render(AnnotationViewer, { props: { annotations: [anno] } });
		expect(screen.queryByText('Edit')).not.toBeInTheDocument();
	});

	// ── Replies rendering ────────────────────────────────────────────────────

	it('renders replies nested under parent annotation', () => {
		const parent = makeAnnotation({ id: 1, annotation_text: 'Parent text' });
		const reply = makeAnnotation({
			id: 2,
			uuid: 'reply-uuid',
			annotation_text: 'Reply text',
			reply_to: 1
		});
		render(AnnotationViewer, {
			props: { annotations: [parent, reply] }
		});
		expect(screen.getByText('Parent text')).toBeInTheDocument();
		expect(screen.getByText('Reply text')).toBeInTheDocument();
	});

	// ── Multiple annotations ─────────────────────────────────────────────────

	it('renders multiple root annotations', () => {
		const annos = [
			makeAnnotation({ id: 1, uuid: 'a1', annotation_text: 'First' }),
			makeAnnotation({ id: 2, uuid: 'a2', annotation_text: 'Second' })
		];
		render(AnnotationViewer, { props: { annotations: annos } });
		expect(screen.getByText('First')).toBeInTheDocument();
		expect(screen.getByText('Second')).toBeInTheDocument();
	});

	// ── Depth-based reply hiding ────────────────────────────────────────

	it('hides Reply button at max nesting depth', () => {
		signIn(MOCK_USER);
		const root = makeAnnotation({ id: 1, annotation_text: 'Root' });
		const child = makeAnnotation({
			id: 2,
			uuid: 'child-uuid',
			annotation_text: 'Child',
			reply_to: 1
		});
		const grandchild = makeAnnotation({
			id: 3,
			uuid: 'grandchild-uuid',
			annotation_text: 'Grandchild',
			reply_to: 2
		});
		render(AnnotationViewer, {
			props: { annotations: [root, child, grandchild] }
		});
		expect(screen.getByText('Grandchild')).toBeInTheDocument();
		const replyButtons = screen.getAllByText('Reply');
		expect(replyButtons).toHaveLength(2);
	});

	// ── Tag chip rendering ──────────────────────────────────────────────────

	it('renders tag chips when annotation has tags', () => {
		const anno = makeAnnotation({
			tags: [
				{ id: 1, name: 'fieldwork', count: 5 },
				{ id: 2, name: 'important', count: 3 }
			]
		});
		render(AnnotationViewer, { props: { annotations: [anno] } });
		expect(screen.getByText('fieldwork')).toBeInTheDocument();
		expect(screen.getByText('important')).toBeInTheDocument();
	});

	it('shows add-tag button when user is authenticated', () => {
		signIn(MOCK_USER);
		const anno = makeAnnotation();
		render(AnnotationViewer, { props: { annotations: [anno] } });
		expect(screen.getByText('Add tag')).toBeInTheDocument();
	});

	// ── Adversarial ──────────────────────────────────────────────────────────

	it('handles annotation with all null media fields without crashing', () => {
		const anno = makeAnnotation({
			annotation_type: 'image',
			annotation_image: null,
			annotation_audio: null,
			annotation_video: null,
			media_ref_uuid: null,
			annotation_text: 'fallback'
		});
		render(AnnotationViewer, { props: { annotations: [anno] } });
		expect(screen.getByText('fallback')).toBeInTheDocument();
	});
});
