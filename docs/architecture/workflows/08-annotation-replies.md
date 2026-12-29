# 08 — Annotation replies (threaded discussion)

A reply is a note with `reply_to`, which points at its parent. A note can have replies, and a reply can have replies; there it ends (`MAX_REPLY_DEPTH` is 2). A reply and its parent are in the same collection.

## Frontend

| Surface | File | Role |
|---|---|---|
| Component | `ui/src/lib/components/AnnotationViewer.svelte` | Puts each reply under its note (`repliesByParent`) and holds the form; fetches nothing |
| Component | `ui/src/lib/components/HoldToAnswer.svelte` | A spoken reply → `annotations.create` with `reply_to` |
| Page | `ui/src/routes/groups/[id]/media/[slug]/+page.svelte` | Asks once for all notes and replies of the recording; gives every reply to both of its lists |
| Page | `ui/src/routes/groups/[id]/media/[slug]/talk/[note]/+page.svelte` | One note with all its replies, to play in a row |
| API client | `ui/src/lib/api.ts` `mediaRelation.createReply` | A typed reply |

The answer of `GET /api/v1/annotate/search/<media_uuid>/` holds the notes and all their replies, so no screen asks for replies.

## Backend

| Endpoint | View | Notes |
|---|---|---|
| `POST /api/v1/media-relation/replies/<annotation_uuid>/` | `AnnotationRepliesView.post` | A typed reply. The recording and the collection come from the parent |
| `GET /api/v1/media-relation/replies/<annotation_uuid>/` | `AnnotationRepliesView.get` | Direct replies only. No screen of ours uses it |
| `POST /api/v1/annotate/` | `AnnotationCreateSet.create` | A spoken reply: a note with a file and `reply_to` |
| `GET /api/v1/media-relation/media-refs/<media_uuid>/` | `MediaRefAnnotationsView.get` | Notes that point at this recording; for the page of the recording |
| Validation | `AnnotationSerializer` (`annotate/serializers.py`) | `validate_reply_to` checks the depth with `compute_depth`; `validate` checks the collection |

Contributors and keepers can reply. `media_relation` has no models of its own; it also holds the bin (see [22](22-admin-soft-delete.md)).

## Flow — post reply

| User sees / does | Wire / server |
|---|---|
| Clicks "Reply"; sees a button to answer by voice, and a field "Write a reply…" | `toggleReplyForm` |
| Types, and clicks "Send the reply"; the button says "Sending…" | `POST /api/v1/media-relation/replies/<uuid>/` |
| Or holds the button and speaks | `POST /api/v1/annotate/` with the sound |
| The reply stands under its note, and the form closes | `showReply` adds it to `localReplies` |
| A typed reply fails: "Your reply was not sent. Please try again." The text stays | Too deep or another collection: 400. A listener: 403 |
| A spoken reply has no network: it waits in the outbox (see [04](04-media-upload.md)) | A refusal shows "Your answer was not sent." |

A note with replies has the link "Follow the whole talk".

## Gotchas

- **A typed reply does not go into the outbox.** Without a network the person must send it again.
- **`POST /api/v1/annotate/` accepts a reply on another recording** of the same collection. Our screens never make one, and the page of the first recording does not show it.
- **`reply_to` is `on_delete=SET_NULL`.** When a parent is erased, its replies become notes of their own.
- **`media_relation` is not in the router** of `urls.py`; it has its own `include`.
- **i18n:** every text comes from `m.*()`.

---
_Doc-vs-code audit: 2026-12-28_
