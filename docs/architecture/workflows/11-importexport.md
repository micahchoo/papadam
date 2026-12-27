# 11 — Import / Export

Bulk import/export of an entire group's media + annotations as an archive bundle. Admin operation; runs server-side via ARQ; user polls request state.

## Frontend

| Surface | File | Role |
|---|---|---|
| Route | `ui/src/routes/settings/+page.svelte` | Import/export tab: triggers requests, lists own pending/complete requests |
| Route | `ui/src/routes/groups/[id]/+page.svelte` | Quick export button (`importexport.requestExport(groupId)`) |
| API client | `ui/src/lib/api.ts` `importexport` | `requestExport`, `requestImport`, `listRequests` |

## Backend

| Endpoint | View | Notes |
|---|---|---|
| `POST /api/v1/export/` | `papadapi.importexport.views.ExportGroupCreateListSet.create` | Body: `{ group: <id> }`; creates IERequest row, enqueues bundling job |
| `GET /api/v1/export/` | `ExportGroupCreateListSet.list` | List requests visible to user |
| `GET /api/v1/export/<id>/` | `ImportExportGroupViewSet.retrieve` | Status + download URL when ready |
| `POST /api/v1/import/` | `ImportGroupCreateSet.create` | Multipart upload of bundle; enqueues import job |
| `GET /api/v1/import/` | `ImportExportGroupViewSet.list` | — |
| `GET /api/v1/userimportexport/` | `UserImportExportViewer` | All requests created by current user |
| Model | `papadapi.importexport.models.IERequest` | `request_type ∈ {import, export}`, `requested_by`, `status`, `created_at`, `payload` (bundle file) |

## Flow — export

| User sees / does | Wire / server |
|---|---|
| On `/settings` → "Import / Export" section, clicks Export on a group (or clicks Export from `/groups/[id]`) | `importexport.requestExport(groupId)` → `POST /api/v1/export/` |
| Row appears in the request table; status badge reads `"Pending"` (amber) | Server creates `IERequest(request_type='export', is_complete=False, detail='')`, enqueues `export_request_task` |
| Row keeps reading `"Pending"` while the job runs (no in-progress, percent, or ETA shown) | ARQ worker bundles media + annotations + tags → writes archive file to `IERequest.requested_file` |
| Polling refresh flips badge to `"Complete"` (green) and renders a `Download` link in the action column | Worker sets `is_complete=True`; `detail` set to a human message (e.g. `"Request completed"`, `"Requested group does not exist"`, `"Not authorized to run export on the requested group"`) |

## Flow — import

| User sees / does | Wire / server |
|---|---|
| On `/settings` → "Import / Export" → "Import data", picks a file, clicks `Import` (button reads `Uploading...` while submitting) | `importexport.requestImport(fd)` → `POST /api/v1/import/` (multipart) |
| Green inline banner: `"Import requested. Status will appear below."`; row appears with badge `"Pending"` (amber) | Server saves bundle to `IERequest.requested_file`, enqueues `import_request_task` |
| Row keeps reading `"Pending"` while the job runs (no progress, percent, or ETA) | ARQ worker: parse JSON → create Group (or merge) → MediaStore rows → Annotation rows → tags |
| Polling refresh flips badge to `"Complete"` (green). No item count, no per-file breakdown, no download link | Worker sets `is_complete=True`; on parser failure also sets `is_complete=True` with `detail="Upload data corrupt. Unable to import"` (see status-state gap below) |

## User-facing status states

State is **derived in the UI** at `ui/src/routes/settings/+page.svelte:823–829` from `is_complete` (BooleanField) and `detail` (TextField). There is no `status` enum on `IERequest` — the model has only `is_authorized`, `is_complete`, `ie_metadata`, `detail`, `requested_file`. The doc-vs-code audit found the four real states the user can observe:

- **pending** — user sees: `"Pending"` (amber text, hardcoded). Covers both queued-but-not-started and actively-running jobs.
- **in_progress** — **Status: partial.** Not modelled. The worker never writes a distinct in-flight state, so it is indistinguishable from `pending` in the UI. No progress bar, no percent, no ETA, no spinner per row — the badge stays `"Pending"` from enqueue until the worker writes `is_complete=True`.
- **complete (export)** — user sees: `"Complete"` (green text, hardcoded), plus a `Download` link in the action column anchored to `req.requested_file` with the native browser `download` attribute. No filename, size, or expiry shown.
- **complete (import)** — **Status: partial.** User sees: `"Complete"` (green text, hardcoded), and nothing else. No `"X items imported"` count, no per-media breakdown, no link to the new group, no "view results" affordance. The user must navigate to `/groups` and guess which one is the new import.
- **failed** — **Status: partial.** The UI branch `{:else if req.detail === 'failed'}` renders `"Failed"` (red text, hardcoded) — but **no code path in `api/papadapi/importexport/tasks.py` ever writes the literal string `'failed'` to `detail`**. The worker writes human messages (e.g. `"Upload data corrupt. Unable to import"`, `"Requested group does not exist"`, `"Not authorized to run export on the requested group"`, `"Requested Media does not exist"`, `"Annotation does not exist"`, `"Unknown request. Not doing anything"`) and **still flips `is_complete=True` on the failure path**. Net effect: failed requests render as **`"Complete"` (green)**, not `"Failed"`. The red `"Failed"` branch is dead. The verbose `detail` text is stored verbatim in the DB but **never rendered in the UI**, so the raw server error does not leak to the user — but it also means the user has no idea why an import succeeded-but-produced-nothing.

## Gotchas

- **No streaming download** — exports build to a file then serve as static. Large groups can OOM the worker; no chunked path exists today.
- **Import deduplication is not formalized** — re-importing the same bundle creates duplicate rows. Bundle includes UUIDs but the importer doesn't always honor them.
- **`status` polling has no websocket** — UI polls `listRequests`. Worth folding into the `events.jobStatus` channel.
- **Annotations don't copy with `archive.copy`** — to migrate media-with-annotations between groups, you need the export/import path, not the copy action (see media-browse.md).
- **`UserImportExportViewer` vs `ImportExportGroupViewSet`** — first is "my requests"; second is "all requests" (admin-gated). Easy to confuse.
- **No `status` enum on the model** — `IERequest` has `is_complete: bool` + `detail: TextField` only. The Backend table above referring to a `status` field is aspirational; UI derives state from `is_complete` and `detail` string-match. A real status enum (`pending|in_progress|complete|failed`) belongs on the model.
- **Failed-import false-positive** — `is_complete=True` is written on both success and failure branches in `tasks.py`, and `detail === 'failed'` never matches what the worker actually writes. Failed imports therefore display as green `"Complete"` with no item count and no error. Highest-impact UX bug in this surface.
- **i18n — all status copy is hardcoded English.** `ui/messages/en.json` has zero entries for the import/export surface. Every user-visible string in `+page.svelte` should route through paraglide `m.*()`:

| String (file:line) | Current | Should be |
|---|---|---|
| `+page.svelte:759` heading | `"Import / Export"` | `m.settings_importexport_heading()` |
| `+page.svelte:763` subheading | `"Import data"` | `m.settings_import_heading()` |
| `+page.svelte:776` label | `"File"` | `m.settings_import_file_label()` |
| `+page.svelte:784` button | `'Uploading...'` / `'Import'` | `m.settings_import_button_uploading()` / `m.settings_import_button_idle()` |
| `+page.svelte:354` banner | `'Import requested. Status will appear below.'` | `m.settings_import_submitted()` |
| `+page.svelte` (error fallback) | `'Failed to submit import.'` | `m.settings_import_submit_failed()` |
| `+page.svelte:795` loading | `'Loading requests...'` | `m.settings_ie_loading()` |
| `+page.svelte:797` empty | `'No import or export requests yet.'` | `m.settings_ie_empty()` |
| `+page.svelte:803–806` table headers | `"Type"`, `"Status"`, `"Requested"` | `m.settings_ie_col_type()` etc. |
| `+page.svelte:825` badge | `"Complete"` | `m.settings_ie_status_complete()` |
| `+page.svelte:827` badge (dead) | `"Failed"` | `m.settings_ie_status_failed()` |
| `+page.svelte:829` badge | `"Pending"` | `m.settings_ie_status_pending()` |
| `+page.svelte:840` link | `"Download"` | `m.settings_ie_download()` |

All entries above are **hardcoded**, none are routed through `m.*()`. Flag for the next i18n sweep.

---
_Doc-vs-code audit: 2026-05-15 — user-facing status states documented; Flow migrated; i18n row added._
