# 08 — Annotation replies (threaded discussion)

Replies are annotations with a `reply_to` pointer to a parent. Depth is capped at 2 (root=0, reply=1, reply-to-reply=2). Same-group constraint enforced at the serializer level.

## Frontend

| Surface | File | Role |
|---|---|---|
| Component | `ui/src/lib/components/AnnotationViewer.svelte` | Computes a `byParent: Record<id, Annotation[]>` map; fetches replies on demand |
| API client | `ui/src/lib/api.ts` `mediaRelation.replies`, `mediaRelation.createReply` | `GET`/`POST` on `/api/v1/media-relation/replies/<annotation_uuid>/` |

Reply rendering pattern in `AnnotationViewer`:
```
on expand:
  mediaRelation.replies(parent.uuid)
    → for each direct reply: mediaRelation.replies(reply.uuid)  // grandchildren
```
That's two levels of fetch, matching the MAX_REPLY_DEPTH=2 cap.

## Backend

| Endpoint | View | Notes |
|---|---|---|
| `GET /api/v1/media-relation/replies/<annotation_uuid>/` | `papadapi.media_relation.views.AnnotationRepliesView.get` | Direct replies (one hop) |
| `POST /api/v1/media-relation/replies/<annotation_uuid>/` | `AnnotationRepliesView.post` | Creates an annotation with `reply_to=<annotation_uuid>` |
| `GET /api/v1/media-relation/media-refs/<media_uuid>/` | `MediaRefAnnotationsView.get` | Reverse-lookup: annotations whose `media_ref_uuid` points at this media (used by media playback page) |
| Helper | `papadapi.annotate.serializers.compute_depth` | Walks `reply_to_id` chain, capped at MAX_REPLY_DEPTH+1 hops |
| Validation | `AnnotationSerializer.validate` | Rejects replies whose parent is in a different group from the target media |

`media_relation` is a views-only app (no models) — it borrows `Annotation` and provides relationship endpoints separately for clarity.

## Flow — load thread for an annotation

| User sees / does | Wire / server |
|---|---|
| Sees parent annotation rendered; clicks expand affordance on the thread | `AnnotationViewer.toggleThread(annotationId, uuid)` flips `expandedThreads`, sets `fetchingReplies[id] = true` |
| Sees "Loading replies…" (`AnnotationViewer.svelte:447`) — a single text line, no skeleton or progress | `await mediaRelation.replies(parent.uuid)` → `GET /api/v1/media-relation/replies/<uuid>/` returns direct replies |
| Still sees "Loading replies…" while grandchildren fan-out runs | `for (const reply of data) { await mediaRelation.replies(reply.uuid) }` — **sequential** awaits in a for-loop (`AnnotationViewer.svelte:107-117`), not `Promise.all`. K direct replies → K serialized GETs |
| Sees nested thread, or "Couldn't load replies" with Retry on top-level failure (grandchildren failures swallowed silently) | `fetchedReplies[parentId]` and `fetchedReplies[replyId]` populated; on top-level catch, `fetchReplyError[parentId] = "Couldn't load replies"` |

## Flow — post reply

| User sees / does | Wire / server |
|---|---|
| Clicks reply affordance; sees inline textarea with placeholder "Write a reply…" (`AnnotationViewer.svelte:468`) | `toggleReplyForm(annotationId)` sets `expandedReplyFor`, clears `replyText` |
| Types body; clicks "Post Reply" button (`AnnotationViewer.svelte:476`); button swaps to "Posting…" while `submittingReply` is true | `await mediaRelation.createReply(parent.uuid, { annotation_text })` → `POST /api/v1/media-relation/replies/<uuid>/` |
| (Server-side, invisible to user) | `AnnotationSerializer.validate` checks `parent.group_id == target_media.group_id`; cross-group → 400 |
| Sees new reply appear nested under parent; form closes | `localReplies[parent.id]` pushed, merged into `byParent` via `allRepliesFor(parent.id)` |
| On failure, sees `replyError` text above textarea | catch branch sets `replyError`; surfaced as red `<p>` at `AnnotationViewer.svelte:463` |

## Latency budget & loading state

Each expand fires 1 `GET` for direct replies, then 1 `GET` per direct reply for grandchildren (capped at depth 2 by `MAX_REPLY_DEPTH`). For a parent with K direct replies, total = **1 + K fetches**.

The grandchildren loop at `AnnotationViewer.svelte:107-117` uses `for (const reply of data) { await mediaRelation.replies(reply.uuid) }` — sequential `await`, not `Promise.all`. The browser does not parallelize these; each blocks the next.

Latency cliffs (typical broadband, ~80–150ms server roundtrip):
- **K=5** ≈ user-perceivable wait (5–6 serial roundtrips, >500ms before nested view appears).
- **K=20** ≈ multi-second wait (1.6–3s wall clock); even if rewritten to `Promise.all`, browsers cap ~6 concurrent requests per host, so K=20 still serializes into ~4 batches.

Loading state today: the only feedback is the text line `<p class="mt-2 font-body text-xs text-gray-400">Loading replies…</p>` at `AnnotationViewer.svelte:447`, gated on `fetchingReplies[annotation.id]`. No skeleton, shimmer, spinner, progress indicator, or per-reply placeholder — the thread area is empty until **all** promises resolve, then the entire subtree appears at once.

**Status:** partial — fetch fans out but UI gives no perceived progress; for K>3 the user has no visual cue distinguishing "still loading" from "stuck."

## Gotchas

- **N+1 fetch on grandchildren** — expanding a parent with K replies fires K extra requests. Worth a server-side flatten endpoint if threads grow.
- **Grandchildren fetched serially, not in parallel** — `AnnotationViewer.svelte:107-117` uses sequential `await` inside a for-loop. Switching to `Promise.all` would cut wall-clock for K≤6; beyond that, browser per-host concurrency cap dominates and a flatten endpoint is the only real fix.
- **No granular loading state** — "Loading replies…" text appears for the entire 1+K fetch; users see a frozen blank area until everything resolves. Per-reply skeletons or progressive rendering would tighten perceived latency.
- **Depth cap is enforced by walking `reply_to_id`** — if data drifts (manual SQL), the cap won't save you.
- **Cross-group reply is a 400, not a silent ignore** — UI must surface the error or users will see "nothing happened."
- **`reply_to` is `on_delete=SET_NULL`** — deleting a parent leaves orphans that look like roots. Soft-delete preserves the pointer.
- **`media_relation` lives outside the DRF DefaultRouter** — included separately as `path('api/v1/media-relation/', include(...))`. Don't expect to find it in router.urls.
- **i18n — user-visible strings in `AnnotationViewer.svelte` are hardcoded English, not routed through paraglide `m.*()`**:

| String | Location | Status |
|---|---|---|
| `"Loading replies…"` | `AnnotationViewer.svelte:447` | hardcoded — should be `m.annotation_replies_loading()` |
| `"Couldn't load replies"` | `AnnotationViewer.svelte:119` | hardcoded — should be `m.annotation_replies_load_error()` |
| `"Retry"` (reply-fetch retry button) | `AnnotationViewer.svelte:455` | hardcoded — should be `m.common_retry()` |
| `placeholder="Write a reply…"` (reply textarea) | `AnnotationViewer.svelte:468` | hardcoded — should be `m.annotation_reply_placeholder()` |
| `"Post Reply"` / `"Posting…"` (submit button) | `AnnotationViewer.svelte:476` | hardcoded — should be `m.annotation_reply_submit()` / `m.annotation_reply_submitting()` |
| `aria-label="Edit annotation"` | `AnnotationViewer.svelte:429` | hardcoded — should be `m.annotation_edit_aria()` |

No `import * as m from '$lib/paraglide/messages'` exists in `AnnotationViewer.svelte` at all; the component pre-dates the paraglide migration and was missed.

---
_Doc-vs-code audit: 2026-05-15 — latency budget + loading state documented; Flow migrated; i18n row added._
