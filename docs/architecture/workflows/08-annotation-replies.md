# 08 — Annotation replies (threaded discussion)

Replies are annotations with a `reply_to` pointer to a parent. Depth is capped at 2 (root=0, reply=1, reply-to-reply=2). Same-group constraint enforced at the serializer level.

## Frontend

| Surface | File | Role |
|---|---|---|
| Component | `ui/src/lib/components/AnnotationViewer.svelte` | Puts each reply under its note (`repliesByParent`); fetches nothing |
| Page | `ui/src/routes/groups/[id]/media/[slug]/+page.svelte` | Asks for all notes and replies of the recording once; gives every reply to both of its lists |
| API client | `ui/src/lib/api.ts` `mediaRelation.createReply` | `POST` on `/api/v1/media-relation/replies/<annotation_uuid>/` |

The answer of `GET /api/v1/annotate/search/<media_uuid>/` holds the notes and all their replies, so no screen asks for replies.

## Backend

| Endpoint | View | Notes |
|---|---|---|
| `GET /api/v1/media-relation/replies/<annotation_uuid>/` | `papadapi.media_relation.views.AnnotationRepliesView.get` | Direct replies (one hop). No screen of ours uses it |
| `POST /api/v1/media-relation/replies/<annotation_uuid>/` | `AnnotationRepliesView.post` | Creates an annotation with `reply_to=<annotation_uuid>` |
| `GET /api/v1/media-relation/media-refs/<media_uuid>/` | `MediaRefAnnotationsView.get` | Reverse-lookup: annotations whose `media_ref_uuid` points at this media (used by media playback page) |
| Helper | `papadapi.annotate.serializers.compute_depth` | Walks `reply_to_id` chain, capped at MAX_REPLY_DEPTH+1 hops |
| Validation | `AnnotationSerializer.validate` | Rejects replies whose parent is in a different group from the target media |

`media_relation` is a views-only app (no models) — it borrows `Annotation` and provides relationship endpoints separately for clarity.

## Flow — post reply

| User sees / does | Wire / server |
|---|---|
| Clicks reply affordance; sees inline textarea with placeholder "Write a reply…" (`AnnotationViewer.svelte:468`) | `toggleReplyForm(annotationId)` sets `expandedReplyFor`, clears `replyText` |
| Types body; clicks "Post Reply" button (`AnnotationViewer.svelte:476`); button swaps to "Posting…" while `submittingReply` is true | `await mediaRelation.createReply(parent.uuid, { annotation_text })` → `POST /api/v1/media-relation/replies/<uuid>/` |
| (Server-side, invisible to user) | `AnnotationSerializer.validate` checks `parent.group_id == target_media.group_id`; cross-group → 400 |
| Sees new reply appear nested under parent; form closes | `localReplies[parent.id]` pushed, merged into `byParent` via `allRepliesFor(parent.id)` |
| On failure, sees `replyError` text above textarea | catch branch sets `replyError`; surfaced as red `<p>` at `AnnotationViewer.svelte:463` |

## Gotchas

- **A reply can be stored on another recording** — the API accepts it inside one collection. Our screens never make one, and the page of the first recording does not show it.
- **Depth cap is enforced by walking `reply_to_id`** — if data drifts (manual SQL), the cap won't save you.
- **Cross-group reply is a 400, not a silent ignore** — UI must surface the error or users will see "nothing happened."
- **`reply_to` is `on_delete=SET_NULL`** — deleting a parent leaves orphans that look like roots. Soft-delete preserves the pointer.
- **`media_relation` lives outside the DRF DefaultRouter** — included separately as `path('api/v1/media-relation/', include(...))`. Don't expect to find it in router.urls.
- **i18n — user-visible strings in `AnnotationViewer.svelte` are hardcoded English, not routed through paraglide `m.*()`**:

| String | Location | Status |
|---|---|---|
| `placeholder="Write a reply…"` (reply textarea) | `AnnotationViewer.svelte:468` | hardcoded — should be `m.annotation_reply_placeholder()` |
| `"Post Reply"` / `"Posting…"` (submit button) | `AnnotationViewer.svelte:476` | hardcoded — should be `m.annotation_reply_submit()` / `m.annotation_reply_submitting()` |
| `aria-label="Edit annotation"` | `AnnotationViewer.svelte:429` | hardcoded — should be `m.annotation_edit_aria()` |

No `import * as m from '$lib/paraglide/messages'` exists in `AnnotationViewer.svelte` at all; the component pre-dates the paraglide migration and was missed.

---
_Doc-vs-code audit: 2026-05-15 — latency budget + loading state documented; Flow migrated; i18n row added._
