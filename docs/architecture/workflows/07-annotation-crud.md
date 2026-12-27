# 07 — Annotation CRUD

Creating, editing, deleting annotations of types text / image / audio / video / media_ref. Annotations are dual-persisted: normalized DB rows (for API + search) AND inside a Y.js CRDT doc keyed on the parent media UUID (for collaborative sync + offline). See `13-crdt-collaboration.md` for the CRDT half.

## Frontend

| Surface | File | Role |
|---|---|---|
| Modal | `ui/src/lib/components/UploadAnnotationModal.svelte` | Type picker → form (text body, file picker for image/audio/video, media-search for media_ref) |
| Modal | `ui/src/lib/components/EditAnnotationModal.svelte` | Edits text body + tags on existing annotation |
| Viewer | `ui/src/lib/components/AnnotationViewer.svelte` | Renders annotations grouped by reply depth; handles delete |
| Route host | `ui/src/routes/groups/[id]/media/[slug]/+page.svelte` | Hosts viewer + upload modal; mediates between API + CRDT layers |
| API client | `ui/src/lib/api.ts` `annotations` | `list`, `byMedia`, `get`, `create`, `update`, `delete` (`POST /api/v1/annotate/`, etc.) |
| CRDT lib | `ui/src/lib/crdt.ts` `addAnnotation`, `deleteAnnotation`, `getLiveAnnotations`, `onAnnotationsChange` | Mirrors of DB writes into the Y.js doc |

## Backend

| Endpoint | View | Notes |
|---|---|---|
| `POST /api/v1/annotate/` | `AnnotationCreateSet.create` | Multipart; serializer validates `media_reference_id`, type, optional file; computes `group` from target media on save |
| `GET /api/v1/annotate/<id>/` | `AnnotationRetreiveSet.retrieve` | Single annotation |
| `GET /api/v1/annotate/search/?media_reference_id=<uuid>` | `AnnotationByMediaRetreiveSet.list` | Annotations for one media item |
| `PATCH /api/v1/annotate/<id>/` | `AnnotationRetreiveSet.partial_update` | Edit text/tags |
| `DELETE /api/v1/annotate/<id>/` | `AnnotationRetreiveSet.destroy` | Soft delete (`is_delete=True`) |
| ARQ task | `papadapi.annotate.tasks.transcode_annotation_audio` | Audio body → HLS |
| ARQ task | `papadapi.annotate.tasks.transcode_annotation_video` | Video body → HLS |
| ARQ task | `papadapi.annotate.tasks.delete_annotate_post_schedule` | Scheduled hard-delete after retention window |
| Model | `papadapi.annotate.models.Annotation` | See data-model doc; type, body fields, `media_reference_id`, `reply_to`, `group` auto-derived |

`AnnotationSerializer` overrides `media_reference_id` to `CharField` (storage holds bare UUIDs despite the `URLField` in the model). Allows blank `annotation_text` for non-text types.

## Stale view (known)

Annotation **edits** silently diverge between viewers. The DB and the Y.js doc go out of sync until a page reload.

- **What's stale:** edits to `annotation_text` and `tags` made via the edit modal. The PATCH succeeds and the editor's own list updates, but the parent media's Y.js doc is never touched.
- **Who is affected:** every *other* viewer who already has the same media page open. They keep rendering the pre-edit text/tags from the live CRDT-backed list until they hard-reload or re-navigate to the page.
- **Who is NOT affected:** viewers who open the media page *after* the edit lands. The initial REST fetch (`annotations.byMedia`) returns the post-edit row, so they see the fresh state. They will, however, become "stale" themselves the next time someone else edits.
- **Why this happens:** `ui/src/lib/components/EditAnnotationModal.svelte:80` calls `annoApi.update(freshAnnotation.uuid, formData)` — a `PATCH /api/v1/annotate/<id>/` and nothing else. There is no corresponding mirror function in `ui/src/lib/crdt.ts`; the file's only exports are `openMediaDoc`, `setAwarenessCursor`, `addAnnotation` (line 156), `deleteAnnotation` (line 193), `getLiveAnnotations`, `onAnnotationsChange`, `getAwarenessStates`. `addAnnotation` and `deleteAnnotation` ARE mirrored from the create/delete flows, so those two mutations propagate live; edits don't. `AnnotationViewer.svelte:496` receives the updated row via the modal's `onSaved` callback and re-emits it through `onAnnotationUpdated`, which swaps the row in the parent's local list — purely client-local state, no Y.js write.
- **Current reconciliation UX:** none. No "edited by X" banner, no toast notifying other viewers, no conflict resolution, no version indicator. Two users editing the same annotation simultaneously will silently overwrite each other — last `PATCH` wins server-side, and neither client knows the other was even there.
- **What design needs to commit to:** pick one of these three. The doc deliberately does not pick a winner.
  1. **Mirror edits into the Y.js doc.** Add an `updateAnnotation(mediaUuid, uuid, patch)` to `ui/src/lib/crdt.ts` and call it from `EditAnnotationModal` after the PATCH succeeds. Pros: matches the create/delete model, true live collaboration. Cons: introduces a second write path and the usual CRDT-vs-server-of-record reconciliation questions (especially around `tags` — `Y.Array<string>` vs. server-canonical tag set).
  2. **Surface staleness to the user.** Keep the REST-only edit path, but have other viewers display a "this annotation was edited — refresh to see changes" affordance when the CRDT and the server disagree (e.g. via a lightweight WS notification, or a periodic background diff). Pros: small, additive, no CRDT schema change. Cons: still not live; staleness becomes a visible product state instead of a hidden one.
  3. **Lock annotation editing to one user at a time.** Use the existing awareness channel (`setAwarenessCursor` / `getAwarenessStates`) to broadcast an "editing annotation X" lock; other viewers' edit buttons go disabled. Pros: sidesteps reconciliation entirely. Cons: blocks legitimate concurrent edits on different annotations of the same media, and locks are themselves a UX failure surface (stale locks after a crash, etc.).

## Orphan annotation state

**Status:** silent — no UX handling today.

An annotation becomes an orphan when its target MediaStore is deleted and the row is subsequently saved. `papadapi.annotate.models.Annotation.compute_group_id` (`api/papadapi/annotate/models.py:135`) catches `MediaStore.DoesNotExist` and returns `None`; `Annotation.save` (line 142) only computes `group` when `not self.group`, so existing rows keep their original group until something writes them again with `group` cleared. The orphan state therefore arises whenever a write path leaves `group` unset (manual nulling, restore from backup, or any future flow that resaves the row after the target media is gone).

**Filtering at the API layer:** none of the viewsets filter `group__isnull=True`. `AnnotationCreateSet.get_queryset` (`api/papadapi/annotate/views.py:53`) composes `build_group_filter` with `is_delete=False`, but `build_group_filter` only narrows when a `group`/`searchFrom`/`searchCollections` param is supplied — when the caller passes none of those (which the `/annotations` route does, see below), orphans appear in the result set. `AnnotationRetreiveSet.get_queryset` (line 147) and `AnnotationByMediaRetreiveSet` (line 232) both filter only on `is_delete=False`. Direct fetches of orphan annotations by uuid succeed; `byMedia` lookups by `media_reference_id` also return the orphan row even though the referenced MediaStore is gone.

**Where orphans surface in the UI:** `ui/src/routes/annotations/+page.svelte` — the global annotations list. The route calls `annoApi.list({page, group?, search?, annotation_type?})` with `filterGroup = 0` by default, so no `group` param is sent and the backend returns orphans alongside live rows. Each row renders a clickable card whose target (line 201) is `href="/groups/{anno.group}/media/{anno.media_reference_id}"`. For an orphan, `anno.group` is `null`, producing `/groups/null/media/<uuid>` — a route the `[id]` param treats as a literal `"null"` group id, and the subsequent media fetch 404s on the deleted MediaStore. The user sees a card that looks identical to every other annotation, clicks it, and lands on a broken page with no explanation that the underlying media is gone.

**Group-scoped listings (`/groups/[id]/media/[slug]`):** because `byMedia` keys on `media_reference_id` and `MediaStore` deletion would have removed the parent media page entirely, orphans do not surface here — the user can't reach the media route to enumerate annotations attached to it. The dead-end is exclusive to the global `/annotations` list and any direct deep link by annotation uuid.

**UI dead-end summary:** orphan annotation card → click → broken `/groups/null/media/<uuid>` route → 404 on media load → no error toast, no "this annotation's media was deleted" affordance, no fallback to a read-only view of the annotation body. The annotation row itself is still readable via the API; the UI just has no surface for it.

## Flow — create annotation

| User sees / does | Wire / server |
|---|---|
| Opens "Create New Annotation" modal, picks type, fills body / file / `media_ref` uuid, clicks "Create" | `annotations.create(formData)` → `POST /api/v1/annotate/` |
| (server-side, invisible to user) | `AnnotationCreateSet.create` saves row; serializer computes `group` via `compute_group_id`; dispatches `transcode_annotation_audio`/`_video` ARQ task if applicable |
| Modal closes; new annotation appears in own list | server returns persisted `Annotation`; `addAnnotation(mediaUuid, persisted)` mirrors into Y.js doc |
| Other viewers on same media page: list re-renders with new annotation | `onAnnotationsChange` fires in `ui/src/lib/crdt.ts` for every connected client |

## Flow — edit

| User sees / does | Wire / server |
|---|---|
| Opens edit modal, changes `annotation_text` or tags, clicks "Save" (button shows "Saving…" while in flight) | `annotations.update(id, patch)` → `PATCH /api/v1/annotate/<id>/` |
| Modal closes; own viewer shows new text/tags | `EditAnnotationModal.svelte:80` invokes `onSaved` → `AnnotationViewer` swaps the row in its local list |
| Other viewers see stale text/tags until reload | no CRDT mirror — see `## Stale view (known)` |

## Flow — delete

| User sees / does | Wire / server |
|---|---|
| Clicks "Delete" on an annotation card | `annotations.delete(id)` → `DELETE /api/v1/annotate/<id>/` |
| (server-side) | soft-delete (`is_delete=True`); `delete_annotate_post_schedule` ARQ task queues hard-delete after retention window |
| Row disappears from own viewer; other viewers' lists update live | `deleteAnnotation(mediaUuid, uuid)` mirrors into Y.js doc; local list filter removes the row; `onAnnotationsChange` fires for peers |
| On failure | viewer sets `deleteError[annotation.id] = 'Delete failed.'` (inline string, hardcoded) |

## Gotchas

- **`media_reference_id` is a `URLField` storing bare UUIDs** — serializer skips URL validation. Don't accidentally "fix" the model field type without a data migration.
- **`group` auto-derives in `Annotation.save()`** via `compute_group_id`. If the target MediaStore is deleted, derivation returns `None` and the annotation has no group — orphan state. See `## Orphan annotation state` above for the UX dead-end this creates on `/annotations`.
- **Audio/video annotation transcode is fire-and-forget** — same anti-pattern cluster as media upload. UI doesn't reflect transcode failure.
- **Stale-view contract** — annotation edits do not propagate live to other viewers; see [`## Stale view (known)`](#stale-view-known) above for the failure mode and the three design options.
- **Soft-delete (`is_delete=True`)**: `delete_annotate_post_schedule` is the hard-delete; check retention window in settings before assuming rows are gone.
- **`media_ref` annotation type** stores the referenced media's UUID in `media_ref_uuid` AND `annotation_text` may contain a caption.
- **i18n: every user-visible string in the annotation surfaces is hardcoded English.** None of the three components import paraglide or call `m.*()`. Concrete inventory:

  | File:line | String | Routing today |
  |---|---|---|
  | `UploadAnnotationModal.svelte:169` | `"Create New Annotation"` (h2) | hardcoded |
  | `UploadAnnotationModal.svelte:174` | `"Time Range"` | hardcoded |
  | `UploadAnnotationModal.svelte:193` | `"Time Range (MM:SS)"` | hardcoded |
  | `UploadAnnotationModal.svelte:195,204` | `"Start"` / `"End"` labels | hardcoded |
  | `UploadAnnotationModal.svelte:199,208` | `placeholder="00:00"` | hardcoded |
  | `UploadAnnotationModal.svelte:217,234` | `"Start Time"` / `"End Time"` | hardcoded |
  | `UploadAnnotationModal.svelte:253` | `"Annotation Type"` (type picker) | hardcoded |
  | `UploadAnnotationModal.svelte:264,275,286` | `"Image file"` / `"Audio file"` / `"Video file"` | hardcoded |
  | `UploadAnnotationModal.svelte:298` | `"Referenced media UUID"` | hardcoded |
  | `UploadAnnotationModal.svelte:304` | `placeholder="xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx"` | hardcoded |
  | `UploadAnnotationModal.svelte:311,315` | `"Description"` / `placeholder="Enter annotation description"` | hardcoded |
  | `UploadAnnotationModal.svelte:320,325` | `"Tags (comma-separated)"` / `placeholder="e.g., important, review"` | hardcoded |
  | `UploadAnnotationModal.svelte:338` | `"Cancel"` button | hardcoded |
  | `EditAnnotationModal.svelte:95` | `aria-label="Edit annotation"` | hardcoded |
  | `EditAnnotationModal.svelte:99` | `"Loading…"` | hardcoded |
  | `EditAnnotationModal.svelte:101` | `"Edit Annotation"` (h2) | hardcoded |
  | `EditAnnotationModal.svelte:109,127` | `"Time Range"` / `"Time Range (MM:SS)"` | hardcoded |
  | `EditAnnotationModal.svelte:129,141` | `"Start"` / `"End"` labels | hardcoded |
  | `EditAnnotationModal.svelte:133,145` | `placeholder="00:00"` | hardcoded |
  | `EditAnnotationModal.svelte:194` | `"Cancel"` button | hardcoded |
  | `EditAnnotationModal.svelte:199` | `"Saving…"` / `"Save"` button | hardcoded |
  | `AnnotationViewer.svelte:119` | `"Couldn't load replies"` error string | hardcoded |
  | `AnnotationViewer.svelte:176` | `"Delete failed."` inline error | hardcoded |
  | `AnnotationViewer.svelte:277` | `"No annotations available."` empty state | hardcoded |
  | `AnnotationViewer.svelte:320` | `"Invalid timestamp"` | hardcoded |
  | `AnnotationViewer.svelte:327` | `alt="Annotation"` | hardcoded |
  | `AnnotationViewer.svelte:353,363` | `aria-label="Remove tag {tag.name}"` / `aria-label="Add tag"` | hardcoded |
  | `AnnotationViewer.svelte:371` | `placeholder="Search tags…"` | hardcoded |
  | `AnnotationViewer.svelte:375,387` | `"Loading…"` / `"No tags found"` | hardcoded |
  | `AnnotationViewer.svelte:414` | `"Cancel"` / `"Reply"` toggle copy | hardcoded |
  | `AnnotationViewer.svelte:429` | `aria-label="Edit annotation"` | hardcoded |
  | `AnnotationViewer.svelte:437` | `"Delete"` button | hardcoded |
  | `AnnotationViewer.svelte:447` | `"Loading replies…"` | hardcoded |
  | `AnnotationViewer.svelte:455` | `"Retry"` button | hardcoded |
  | `AnnotationViewer.svelte:468` | `placeholder="Write a reply…"` | hardcoded |

  Project rule: user-visible English in `ui/` must route through paraglide `m.*()`. Every row above is a violation. There is no in-app delete-confirmation prompt today — delete fires immediately on click, no `confirm()` call in the viewer.

---
_Doc-vs-code audit: 2026-05-15 — Stale view promoted to dedicated section. Confirmed `EditAnnotationModal.svelte` calls REST only; no `updateAnnotation` exists in `ui/src/lib/crdt.ts`._
_Doc-vs-code audit: 2026-05-15 — orphan-annotation state documented; Flow migrated; i18n row added._
