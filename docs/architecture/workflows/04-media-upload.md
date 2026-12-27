# 04 — Media upload (file → HLS)

User uploads an audio/video/image/document file to a group; backend stores the original, dispatches an ARQ job to transcode to single-variant HLS, and the UI can poll job status until the media becomes playable.

## Frontend

| Surface | File | Role |
|---|---|---|
| Modal | `ui/src/lib/components/UploadMediaModal.svelte` | File picker + tag input + extra-question form → `archive.create(formData)` |
| Entry | `ui/src/routes/groups/[id]/+page.svelte` | Hosts the modal; on success pushes new media into `groupMediaList` |
| API client | `ui/src/lib/api.ts` `archive.create`, `events.jobStatus` | Multipart POST; status polling |
| Service worker | `ui/src/service-worker.ts` `BackgroundSyncPlugin('upload-queue')` | Queues failed `POST /api/v1/archive/` uploads for retry when back online |

Frontend sends `multipart/form-data` with the file, plus tag IDs and `extra_group_response` JSON.

## Backend

| Endpoint | View / Task | Notes |
|---|---|---|
| `POST /api/v1/archive/` | `MediaStoreCreateSet.create` | Saves MediaStore row, file under `archive/<md5>.<ext>`, enqueues `convert_to_hls` |
| ARQ task | `papadapi.archive.tasks.convert_to_hls` | ffprobe → identify codec → ffmpeg → HLS playlist + segments → `upload_to_storage` |
| ARQ task | `papadapi.archive.tasks.convert_to_hls_audio` | Audio-only path (single rendition, AAC) |
| ARQ task | `papadapi.archive.tasks._set_status` | Updates `MediaStore.processing_status` so the UI can show progress |
| `GET /api/v1/events/jobs/<job_id>/` | `papadapi.events.views.JobStatusView` | Returns ARQ job state for polling |
| Model | `papadapi.archive.models.MediaStore` | `upload`, `uuid`, `processing_status`, `orig_name`, `orig_size`, `file_extension`, `group`, `created_by`, `tags`, `extra_group_response` |

`ProcessingStatus` choices: `YET_TO_PROCESS`, `VIDEO_IDENTIFIED`, `AUDIO_IDENTIFIED`, `PROCESSING_STARTED`, etc.

## Flow

What the user sees vs. what's on the wire. The modal blocks the form behind a phase string + spinner — no progress bar, no percent, no ETA, no cancel — then auto-closes 1.2s after `status === 'complete'`. The media page does not poll; the user has to refresh.

```
USER-VISIBLE                                   WIRE / SERVER
──────────────────────────────────             ─────────────────────────────────────
form fields + "Submit" / "Cancel"
   │
   ▼ click Submit
modal swaps to: "Uploading…"        ◄──────►   POST /api/v1/archive/ (multipart)
(no %, no bytes-sent, Cancel gone)             ├─► saves file + MediaStore row
   │                                           └─► enqueues ARQ job
   │                                           returns { uuid, job_id }
   ▼ response received
modal text: "Queued…"  + spinner    ◄──────►   pollJob(job_id) → GET /api/v1/events/jobs/<job_id>/
   │                                           (client polls; page route does NOT)
   ▼ poller reports status='in_progress'
modal text: "Converting…" + spinner            ARQ worker runs convert_to_hls:
   │                                             _set_status(PROCESSING_STARTED)
   │                                             _run_ffprobe → _parse_probe_output
   │                                             ffmpeg → HLS playlist + segments
   │                                             upload_to_storage → MEDIA_ROOT/archive/<uuid>/
   ▼ poller reports status='complete'            _set_status(DONE)
modal text: "Complete!" (green)
   │  (1200ms later)
   ▼ modal auto-closes
back on group page — list already has new row from optimistic append.

If user navigates to /groups/<id>/media/<slug> while still processing:
   media page shows the static line
     "Media is being processed. Refresh the page to check progress."
   page does NOT poll; user must hit reload to discover transcode finished.
```

Error branches (same modal slot):
- poller returns `'failed'` or `'not_found'` → text becomes `"Processing failed"` (red is implicit via `uploadState='error'`, but the spinner is gone because the form view re-renders only on error during idle; in the processing branch the user sees the text only).
- network/exception during `archive.create` → text becomes `"Upload failed"`, form re-appears with the error line.

## Flow — offline retry

| User sees / does | Wire / server |
|---|---|
| (no UI hint that upload went offline; modal text may still read `"Uploading…"` until the SW intercepts) | `POST /api/v1/archive/` from page fails offline; service worker's `NetworkOnly` route catches it and `BackgroundSyncPlugin('upload-queue')` enqueues the request in IndexedDB (`workbox-background-sync` DB). |
| (no banner, no badge — user can close the tab or modal and lose all awareness that an upload is pending) | Request sits in `upload-queue` for up to `maxRetentionTime: 7 days`. |
| (no notification fires when the browser regains connectivity) | Browser dispatches `sync` event → `onSync({ queue })` runs: `refreshAccessToken()` first, then `queue.shiftRequest()` loop replays each request with fresh `Authorization` header. |
| (if user re-opens `UploadMediaModal`, queued items appear under "Pending uploads (N)" with a "Retry all" button — this is the only UI surface for the queue) | Successful replays land server-side and enqueue ARQ jobs as normal; **no message is `postMessage`'d back to clients on success**, so any open page does not refresh `groupMediaList`. |
| (if auth refresh fails) | `notifyClientsAuthExpired()` `postMessage({ type: 'AUTH_EXPIRED' })` to all clients; SW throws so workbox retries on next `sync` event. |

## Offline upload visibility gap

**Status:** partial — plumbing live, surface missing.

- **Queue exists, persisted.** Failed `POST /api/v1/archive/` requests are stored in IndexedDB by `BackgroundSyncPlugin('upload-queue')` in `ui/src/service-worker.ts` (workbox-managed object store). They survive tab/browser close for up to 7 days.
- **The only UI surface is inside `UploadMediaModal.svelte`.** The modal calls `getQueuedUploads()` on mount and renders a "Pending uploads (N)" list with a "Retry all" button and per-row "Discard" links. If the modal is never re-opened, the user has no way to see what is queued.
- **No banner / badge / counter on the group page.** `ui/src/routes/groups/[id]/+page.svelte` does not import `getQueuedUploads`, does not subscribe to a queue store, and renders nothing referencing offline state. There is no "N uploads pending" pill next to the Upload Media button, no toast, no top-of-page banner.
- **No `navigator.onLine` listener anywhere in the flow.** Neither the modal nor the group page reacts to offline/online transitions; the offline state is invisible until the user happens to open the modal.
- **`sync` replay is silent.** When workbox dispatches `sync` and the queued uploads succeed, the service worker does NOT `postMessage` clients (only the `AUTH_EXPIRED` failure path does). Replayed uploads land in the database; any open page still shows stale `groupMediaList`. The optimistic append that happened at modal-submit time is lost if the user reloaded in between — there is no reconciliation pass.
- **Implication for the user.** If a user submits an upload while offline, closes the modal (or the tab), comes back online, and never re-opens the modal, the upload completes server-side with zero acknowledgement in the UI. They will only discover it next time they reload the group page and notice an extra row.

## Gotchas

- **Two registered viewsets on `archive/`**: `MediaStoreCreateSet` and `MediaStoreUpdateSet`. Create = `POST/list`; Update = `retrieve/update/destroy`. Both share `r"archive"` in the router.
- **`convert_to_hls` is fire-and-forget** — anti-pattern cluster flags 85 uses of bare task dispatch project-wide. Failures land in the ARQ deadletter but don't surface to the user unless the UI polls `events.jobStatus`.
- **File deduplication via MD5** in `upload_to` — two uploads of the same bytes share storage but get distinct `MediaStore` rows. Delete one and the file may still be referenced by the other.
- **`extra_group_response` is `default=list`, never `[]` literal** — mutable default would be shared across rows.
- **No virus scanning** — uploaded files are trusted. Worth flagging if the deployment is public.
- **Upload progress UX is text-only — no bar, no ETA, no cancel**. `UploadMediaModal.svelte` replaces the form with a single line of phase copy: `"Uploading…"` while the multipart POST is in flight, then `"Queued…"` on response, `"Converting…"` when `pollJob` reports `status === 'in_progress'`, and `"Complete!"` on `'complete'`. There is no percentage (the `fetch` upload has no progress hook), no bytes-sent counter, no time estimate, and no cancel button — the "Cancel" button only exists in the idle form view; once `uploadState` flips to `'uploading'` it is unmounted. The only visual besides the text is a CSS spinner.
- **No auto-refresh after transcode**. When the modal auto-closes 1.2s after `'complete'`, the user is back on the group page (which got an optimistic `groupMediaList` append at upload time). If the user instead navigates to `/groups/<id>/media/<slug>` while `recording.upload` is still null, the page renders the static fallback line `"Media is being processed. Refresh the page to check progress."` — verbatim from `ui/src/routes/groups/[id]/media/[slug]/+page.svelte`. The route's `onMount` calls `archive.get(uuid)` exactly once and does not import `events.jobStatus`; there is no interval, no SSE, no reactive re-fetch. The user must manually reload to discover the HLS URL is ready.
- **i18n debt — every user-visible string in this workflow is hardcoded English.** Project rule: strings in `ui/` must route through paraglide `m.*()`. Neither `UploadMediaModal.svelte` nor the media page imports paraglide, and `grep -E "\bm\.[a-zA-Z_]+\("` returns zero hits in any file touched by this flow. Verbatim inventory:

  | String | File:line | Status |
  |---|---|---|
  | `"Uploading…"` | `ui/src/lib/components/UploadMediaModal.svelte:123` | hardcoded — needs `m.*()` |
  | `"Queued…"` | `ui/src/lib/components/UploadMediaModal.svelte:90` and `:99` | hardcoded — needs `m.*()` |
  | `"Converting…"` | `ui/src/lib/components/UploadMediaModal.svelte:99` | hardcoded — needs `m.*()` |
  | `"Complete!"` | `ui/src/lib/components/UploadMediaModal.svelte:93` | hardcoded — needs `m.*()` |
  | `"Processing failed"` | `ui/src/lib/components/UploadMediaModal.svelte:96` | hardcoded — needs `m.*()` |
  | `"Upload failed"` | `ui/src/lib/components/UploadMediaModal.svelte:109` | hardcoded — needs `m.*()` |
  | `"Media is being processed. Refresh the page to check progress."` | `ui/src/routes/groups/[id]/media/[slug]/+page.svelte:209` | hardcoded — needs `m.*()` |

---
_Doc-vs-code audit: 2026-05-15 — offline queue visibility gap documented; Flow — offline retry migrated; i18n row added._
