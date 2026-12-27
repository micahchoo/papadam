# 23 — Mobile & touch flows

**Status:** partial — responsive layout via Tailwind; touch-specific flows mostly unexamined.

The app is built on a SvelteKit + Tailwind shell with a viewport meta (`width=device-width, initial-scale=1` in `ui/src/app.html`). Layout responds at Tailwind's default `sm/md/lg` breakpoints (21 responsive class usages across `ui/src`), and the service worker (14) enables offline navigation. Beyond that, no touch-event handlers, no in-browser capture, no drag-and-drop library, and no PWA install affordance exist today — mobile is a side-effect of responsive CSS, not a designed flow.

## Frontend

| Surface | File | Role |
|---|---|---|
| Viewport meta | `ui/src/app.html` | `<meta name="viewport" content="width=device-width, initial-scale=1" />` — only mobile primitive at the document level |
| Tailwind config | `ui/tailwind.config.js` | Default breakpoints (`sm 640`, `md 768`, `lg 1024`, `xl 1280`, `2xl 1536`); no custom `screens` overrides |
| Responsive layout | `ui/src/routes/+layout.svelte`, `routes/groups/+page.svelte`, `routes/groups/[id]/media/[slug]/+page.svelte`, `routes/annotations/+page.svelte` | Stack-to-row patterns via `flex-col md:flex-row`, `grid-cols-1 md:grid-cols-2 lg:grid-cols-3` — the only mobile adaptation |
| Annotation modal | `ui/src/lib/components/UploadAnnotationModal.svelte` | File-input based; **no `MediaRecorder` / `getUserMedia` capture**. Modal container is `w-[500px]` (fixed width — not fluid) |
| Exhibit edit page | `ui/src/routes/exhibits/[uuid]/edit/+page.svelte` | Reorder is **button-driven** (up/down chevrons, `handleMoveBlock`); no drag library, no touch backend |
| Service worker | `ui/src/service-worker.ts` | Offline shell + upload-queue (see 14). No install prompt, no `beforeinstallprompt` handler, no `<link rel="manifest">` in `app.html` |
| Static assets | `ui/static/` | Empty — no `manifest.webmanifest`, no PWA icons, no `apple-touch-icon` |

No matches were found in `ui/src/**` for `ontouchstart`, `onpointerdown`, `touchstart`, `pointerdown`, `TouchEvent`, `PointerEvent`, `MediaRecorder`, or `getUserMedia`. The app relies entirely on browser-default touch-to-click synthesis.

## Backend

No mobile-specific endpoints. The DRF API treats all clients identically — User-Agent is not inspected for capability negotiation, and there is no separate `/mobile/` or device-class routing. Uploads, annotations, and exhibit edits use the same endpoints documented in 04, 07, and 10.

## Flow — annotation creation on touch

| User sees / does | Wire / server |
|---|---|
| taps "Create annotation" on media page (06) → `UploadAnnotationModal.svelte` opens (fixed `w-[500px]` — overflows narrow phones) | local state `showAnnotationModal = true` |
| picks type from `<select>` (text / image / audio / video / media_ref) — native OS picker on mobile | `annotationType = $state<AnnotationType>('text')` |
| for `audio`/`video`: taps `<input type="file" accept="audio/*">` / `accept="video/*"` — OS sheet appears | `handleAudioChange` / `handleVideoChange` assigns to `audioFile` / `videoFile` |
| (on iOS/Android the OS file sheet typically offers "Record audio"/"Take video" alongside library pick — this is OS-provided, not app-built) | the modal does NOT call `MediaRecorder` or `navigator.mediaDevices.getUserMedia` — only `(e.target as HTMLInputElement).files?.[0]` |
| sets start/end via `<input type="range">` or MM:SS text field, or taps "Set start"/"Set end" capture button | `handleStartChange` / `handleTimestampStart` / `tapSetStart` mutate `newAnnotation.start` |
| taps "Create Annotation" | `POST /api/v1/annotate/` multipart with `annotation_audio` / `annotation_video` field — same path as desktop (07) |

In-browser recording is **not implemented**. Capture via the OS-provided file picker is the only path, and it depends entirely on the mobile browser's native handling of `accept="audio/*"` / `accept="video/*"`.

## Flow — exhibit reorder on touch

| User sees / does | Wire / server |
|---|---|
| opens `/exhibits/<uuid>/edit` | `routes/exhibits/[uuid]/edit/+page.svelte` `onMount` → `exhibits.get(uuid)` |
| sees ordered `<ol>` of blocks; each row has two small buttons: ▲ (`&#9650;`) and ▼ (`&#9660;`) | `<button aria-label="Move block up">` / `aria-label="Move block down"` |
| taps ▲ on a block → block moves up one slot | `handleMoveBlock(blockId, 'up')` → optimistic local swap → `POST /api/v1/exhibit/<uuid>/blocks/reorder/` with `[block_ids…]` |
| on failure, row snaps back | catch branch swaps optimistic state back, sets `blockActionError = 'Failed to reorder blocks.'` |

**Touch drag is not supported.** There is no `svelte-dnd-action`, no `sortablejs`, no HTML5 drag, and no pointer/touch handler. Reorder works on touch only because the chevron buttons are tappable — but the targets are small (`px-1 text-xs`, well under the 44×44 px recommended hit area).

## Gotchas

- **Drag-and-drop library + touch:** none installed. Exhibit reorder is implemented with up/down chevron buttons rather than drag — works on touch but the chevron tap targets are smaller than the 44×44 px iOS HIG / Material recommendation. Any future drag library must explicitly declare touch backend support (e.g. `svelte-dnd-action` covers pointer events; native HTML5 `draggable` does not work on touch without a polyfill).
- **No native PWA install prompt** wired. `ui/src/app.html` has no `<link rel="manifest">`; `ui/static/` contains no `manifest.webmanifest` or icon set; no `beforeinstallprompt` listener exists. The service worker is registered (14) so the page works offline once visited, but browsers will not surface an "Add to home screen" prompt.
- **MediaRecorder for audio/video annotation:** not used. `UploadAnnotationModal.svelte` renders `<input type="file" accept="audio/*" onchange={handleAudioChange} />` (and the `video/*` equivalent) — capture relies entirely on the mobile OS's file-picker offering a "Record" option. Quote: `accept="audio/*"` / `accept="video/*"` with `onchange={handleAudioChange}` / `onchange={handleVideoChange}`; the handlers do `(e.target as HTMLInputElement).files?.[0] ?? null` and stop there.
- **Fixed-width modals:** `UploadAnnotationModal.svelte` uses `class="w-[500px]"` on the dialog container — overflows the viewport on phones narrower than 500 px. No `max-w-full` fallback; horizontal scroll is the failure mode.
- **No touch / pointer handlers anywhere in `ui/src`** — `grep` for `ontouchstart`, `onpointerdown`, `touchstart`, `pointerdown`, `TouchEvent`, `PointerEvent` returns zero matches. Behavior on touch is whatever the browser synthesizes from `click`, `change`, and `input` events.
- **i18n:** mobile flows reuse desktop strings; no mobile-specific copy today. Mobile-specific affordances ("Tap to record", "Pinch to zoom", "Swipe to delete") do not exist, so the question is moot — but if any are added they need paraglide `m.*()` routing per project convention.

---
_Doc-vs-code audit: 2026-05-15 — new stub; mobile/touch flows largely unexamined._
