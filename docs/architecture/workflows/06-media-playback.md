# 06 — Media playback (HLS + transcript)

Playing a media item: loading the HLS manifest via `hls.js` and fetching the transcript if available. (Awareness/playhead-broadcast is not wired today — see Flow note below and `13-crdt-collaboration.md`.)

## Frontend

| Surface | File | Role |
|---|---|---|
| Route | `ui/src/routes/groups/[id]/media/[slug]/+page.svelte` | Media detail page; loads media via `archive.get(uuid)`, opens MediaPlayer + AnnotationViewer |
| Component | `ui/src/lib/components/MediaPlayer.svelte` | Wraps `<video>` / `<audio>` with `hls.js`; emits `loadedmetadata`, `timeupdate` |
| Library | `ui/src/lib/hls.ts` | Thin wrapper choosing native HLS (Safari) vs `hls.js` (other browsers) |
| Store | `ui/src/lib/stores.ts` `selectedMediaDuration`, `playbackPosition` | `playbackPosition` is set by MediaPlayer on `timeupdate`; consumed only by `UploadAnnotationModal`. **No awareness broadcast happens today** — no UI surface calls `setAwarenessCursor` (could be wired in future; see `13-crdt-collaboration.md`). |
| Transcript fetch | direct `fetch(url)` in the media route (`+page.svelte:115`) | Pulls plain-text transcript when present on the media row |

## Backend

| Endpoint | View | Notes |
|---|---|---|
| `GET /api/v1/archive/<uuid>/` | `MediaStoreUpdateSet.retrieve` | Includes signed/direct path to HLS manifest |
| `GET /api/v1/archive/<uuid>/transcript/` | `papadapi.archive.views.MediaStoreTranscriptView` | Returns transcript JSON or 404 |
| `GET /media/archive/<uuid>/index.m3u8` + segments | Django static / nginx `MEDIA_URL` | Served as plain static after HLS transcode produces them |
| Transcript producer | `transcribe/worker.py` (dormant — see `papadam-9111`) | Whisper-based; not currently dispatched in the live pipeline |

## Silent fail — transcript fetch

The transcript pipeline has three user-visible states that collapse to two UI strings — designers cannot rely on the UI to distinguish "never had one" from "server is broken."

**User-visible states:**
- (a) **No transcript ever** — the media row has no `transcript_vtt_url`. The entire transcript block is hidden (`+page.svelte:213`: `{#if $showTranscript && recording.transcript_vtt_url}`). User sees nothing about transcripts.
- (b) **Transcript present** — fetch returns 2xx, `parseVtt` succeeds. User sees a `<details>` block with the transcript text (`+page.svelte:226-230`).
- (c) **Transcript URL exists but fetch fails (4xx/5xx, network error, parse error)** — caught and swallowed. User sees "Transcript unavailable." (`+page.svelte:232`).

**Code evidence** — `ui/src/routes/groups/[id]/media/[slug]/+page.svelte:112-123`:

```ts
async function loadTranscript(url: string) {
    loadingTranscript = true;
    try {
        const resp = await fetch(url);
        if (!resp.ok) throw new Error(`${resp.status}`);
        transcriptText = parseVtt(await resp.text());
    } catch {
        transcriptText = '';   // line 119 — any error collapses to empty string
    } finally {
        loadingTranscript = false;
    }
}
```

The error branch unconditionally sets `transcriptText = ''`. Status code, error body, and network-vs-HTTP distinction are all discarded.

**The UX failure:** states (b-empty) and (c) render the same string ("Transcript unavailable."). State (a) is silent entirely. A user encountering a transient 500 has no signal that retrying later would work — and an operator looking at the UI cannot tell whether the transcript service is down.

**What design needs to commit to:** a deliberate three-way split, not a default. Each state must declare its own copy and affordance. Whether the right shape is "Transcript unavailable — try again later" with a retry button for (c), a hidden block for (a), and the existing reader for (b) is a product decision, not a doc-author guess. The point is: today they are indistinguishable, and that is a silent fail.

## Accessibility

What ships today, axis by axis, verified against `MediaPlayer.svelte` and the media route.

| Axis | What exists | Evidence | Status |
|---|---|---|---|
| Native HLS vs `hls.js` controls | Both branches surface **native browser controls** via the HTML5 `controls` attribute — there is no app-rendered transport UI. The only custom controls are two skip buttons rendered below the player. | `MediaPlayer.svelte:149` (`<audio {controls}>`), `:160` (`<video {controls}>`), `:204` (fallback `<video {controls}>`); skip buttons `:184-197` (`aria-label="Skip back/forward {N} seconds"`). | **Status:** live |
| Captions (WebVTT cue-track synced to playback) | A `<track kind="captions">` element is attached to the `<video>` whenever `transcriptUrl` is set; `default` is keyed to the same flag, so the cue track auto-enables. The transcript worker emits WebVTT (`transcript_vtt_url`), so cues sync to playback when present. Audio element has no `<track>`. | `MediaPlayer.svelte:166`: `<track kind="captions" src={transcriptUrl} label="Captions" default={!!transcriptUrl} />`. Caption label hardcoded (see i18n row). | **Status:** live (video only — audio path has no captions) |
| Transcript panel (separate static `<details>` block) | A `<details>`/`<summary>` block renders the parsed VTT text as plain prose, gated by the `showTranscript` setting and the row's `transcript_vtt_url`. Independent from the captions cue-track — different surface, different copy, different failure mode (see `## Silent fail — transcript fetch`). | `+page.svelte:213-233`; `<summary>Transcript</summary>` at `:228`; body at `:230`. | **Status:** live |
| Keyboard map (app-level) | None. Skip buttons are reachable via Tab (default focus) and Space/Enter (default button activation), but there are no `onkeydown`/`onkeyup` handlers in `MediaPlayer.svelte`. Native `<video>`/`<audio>` controls provide the browser's own key handling (Space, arrows in Chromium); no app-level shortcuts (j/k/l, comma/period frame-step, c for captions) are bound. | `grep -nE 'keydown\|keyup\|onkey' MediaPlayer.svelte` → no matches. Default browser controls only — no app-level keymap. | **Status:** not implemented |
| AD (audio description) track | No `<track kind="descriptions">` is rendered; the worker pipeline emits one VTT (captions) and the data model has one URL (`transcript_vtt_url`). No surface for a separate descriptive-audio track. | `MediaPlayer.svelte:166` (only `kind="captions"`); no `descriptions` track anywhere in the component tree. | **Status:** not implemented |

## Flow — open media page

| User sees / does | Wire / server |
|---|---|
| Navigates to `/groups/[id]/media/[slug]` | route load → `archive.get(mediaUuid)` (`GET /api/v1/archive/<uuid>/`) |
| Page renders skeleton, then media metadata | `mediaRelation.mediaRefs(mediaUuid)` (`GET /api/v1/media-relation/media-refs/<uuid>/`) |
| Transcript block (if `transcript_vtt_url` present and `showTranscript` enabled): user clicks "Show transcript" | `fetch(transcriptUrl)` from `+page.svelte:115` (`GET /api/v1/archive/<uuid>/transcript/`); parses VTT to plain text |
| MediaPlayer + AnnotationViewer render | `openMediaDoc(mediaUuid, { wsUrl, token, … })` opens the CRDT room (see `13-crdt-collaboration.md`) |
| Native browser controls appear on `<video>`/`<audio>` (HLS manifest attached via `attachHls`) | `MediaPlayer` calls `attachHls(el, src, startLevel, onError)`; on `.m3u8` + `Hls.isSupported()` → `hls.js` loads manifest; else direct `el.src = url` (native HLS in Safari) |
| Player fires `loadedmetadata` | `selectedMediaDuration.set(seconds)` — local store only |
| Player fires `timeupdate` (~4 Hz during playback) | `playbackPosition.set(currentTime)` — local store only |

(NOTE: not wired today — awareness API exists in `crdt.ts` but no UI surface calls `setAwarenessCursor`; see `13-crdt-collaboration.md`.)

## Gotchas

- **HLS is single-variant** (no adaptive bitrate ladder) — fine for archives, not for live or high-quality streaming.
- **Native HLS in Safari ≠ `hls.js`** — feature parity is mostly there but error events differ; the wrapper has to normalize.
- **Transcript fetch silently collapses error states** — see `## Silent fail — transcript fetch` above. Any non-2xx, network error, or parse failure renders the same string as a transcript that came back empty.
- **Transcribe service is dormant** (`papadam-9111`) — transcripts in DB are from older imports or manual upload. Don't promise live transcription in UX copy.
- **`playbackPosition` is set every `timeupdate` (~4Hz) but not broadcast** — store updates are local-only today. If awareness broadcast is wired later, y-protocols throttling will matter; until then this is a single-tab concern.
- **i18n: every user-visible string on this surface is hardcoded English** — neither `MediaPlayer.svelte` nor the media route imports paraglide's `m.*()`. Strings flagged today:

  | String | File:line | Routed via `m.*()`? |
  |---|---|---|
  | `"Your browser does not support the audio element."` | `ui/src/lib/components/MediaPlayer.svelte:155` | hardcoded |
  | `"Your browser does not support the video element."` | `ui/src/lib/components/MediaPlayer.svelte:167` | hardcoded |
  | `label="Captions"` (caption track label exposed in browser UI) | `ui/src/lib/components/MediaPlayer.svelte:166` | hardcoded |
  | `aria-label="Skip back {N} seconds"` | `ui/src/lib/components/MediaPlayer.svelte:187` | hardcoded |
  | `aria-label="Skip forward {N} seconds"` | `ui/src/lib/components/MediaPlayer.svelte:194` | hardcoded |
  | `alt="Media"` (image-type media) | `ui/src/lib/components/MediaPlayer.svelte:143` | hardcoded |
  | `alt="Pinned annotation"` (overlay image) | `ui/src/lib/components/MediaPlayer.svelte:175` | hardcoded |
  | `"Loading..."` (page-level) | `ui/src/routes/groups/[id]/media/[slug]/+page.svelte:159` | hardcoded |
  | `aria-label="Options"` | `ui/src/routes/groups/[id]/media/[slug]/+page.svelte:177` | hardcoded |
  | `"Edit"` (menu item) | `ui/src/routes/groups/[id]/media/[slug]/+page.svelte:183` | hardcoded |
  | `"Delete"` (menu item + confirm button) | `+page.svelte:189`, `:345` | hardcoded |
  | `"Media is being processed. Refresh the page to check progress."` | `+page.svelte:199` (approx) | hardcoded |
  | `"Show transcript"` (reveal button) | `+page.svelte:223` | hardcoded |
  | `"Loading transcript…"` | `+page.svelte:225` | hardcoded |
  | `"Transcript"` (`<summary>` label) | `+page.svelte:228` | hardcoded |
  | `"Transcript unavailable."` | `+page.svelte:232` | hardcoded |
  | `"Annotations"` (right-column heading) | `+page.svelte:268` | hardcoded |
  | `"Referenced in"` (relation heading) | `+page.svelte:301` | hardcoded |
  | `"Confirm Delete"` / `"Are you sure you want to delete this media?"` | `+page.svelte:337-338` | hardcoded |
  | `"Cancel"` (confirm modal) | `+page.svelte:342` | hardcoded |

  No paraglide import exists in either file today; every row above is a candidate for routing through `m.*()`.

---
_Doc-vs-code audit: 2026-05-15 — awareness broadcast claim corrected; transcript silent-fail promoted to dedicated section. Verified against media page route._
_Doc-vs-code audit: 2026-05-15 — accessibility section added; Flow migrated; i18n row added._
