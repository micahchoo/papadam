# 09 — Annotation & media tagging

Adding/removing M2M tags on annotations and media. Tags are shared across both — adding a tag named "fieldwork" to a media item and the same tag to an annotation references the same `Tags` row.

## Frontend

| Surface | File | Role |
|---|---|---|
| Component | `ui/src/lib/components/AnnotationViewer.svelte` | Live tag chips with add (`+`) / remove (`×`) and autocomplete dropdown — the only interactive tag editor on annotations today |
| Component | `ui/src/lib/components/EditAnnotationModal.svelte` | Renders existing tags read-only as chips (lines 164–170); no add/remove UI in the modal itself |
| Component | `ui/src/lib/components/EditMediaModal.svelte` | No tag UI today — media tags are mutated via the `archive.addTag` / `archive.removeTag` endpoints elsewhere (e.g. archive item views), not from this modal |
| Component | `ui/src/lib/components/SearchSort.svelte` | Filter media by tag chips (client-side intersect on `groupMediaList`) |
| API client | `ui/src/lib/api.ts` `tags`, `annotations.addTag/removeTag`, `archive.addTag/removeTag` | List tags, mutate per-row tags |

Tags list is consumed read-only on the frontend — creation today happens by name when the user types a new tag in the autocomplete and the backend creates the row server-side.

## Backend

| Endpoint | View | Notes |
|---|---|---|
| `GET /api/v1/tags/` | `papadapi.common.views.TagsViewSet.get` | All tags with usage counts |
| `POST /api/v1/tags/` | `TagsViewSet` (CreateModelMixin) | Create — exposed by mixin; not called from UI today |
| `POST /api/v1/annotate/add_tag/` | `AnnotationAddTag.create` | Body: `{ annotation_id, tag_name }` |
| `POST /api/v1/annotate/remove_tag/` | `AnnotationRemoveTag.create` | — |
| `POST /api/v1/archive/add_tag/` | `MediaStoreAddTag.create` | — |
| `POST /api/v1/archive/remove_tag/` | `MediaStoreRemoveTag.create` | — |
| `GET /api/v1/grouptaggraph/<id>/` | `GroupTagGraphView.retrieve` | Merged counts of media tags + annotation tags for a group; powers group-level tag visualisation |
| Helper | `papadapi.common.tag_graph.tag_graph` | Counts `MediaStore.tags` + `Annotation.tags` of the items that this person may read |
| Model | `papadapi.common.models.Tags` | `name`, `count` (denormalized — see gotcha) |

`TagsViewSet` only inherits `CreateModelMixin, ListModelMixin, GenericViewSet` (see `api/papadapi/common/views.py:39–48`) — there is **no** `UpdateModelMixin` or `DestroyModelMixin`, so PATCH/PUT/DELETE on a tag returns 405.

## Flow — add tag to an annotation

| User sees / does | Wire / server |
|---|---|
| Clicks `+` button on an annotation chip row (`aria-label="Add tag"`) | `openTagDropdown(annotationId)` opens local dropdown; lazy-loads `tagsApi.list()` → `GET /api/v1/tags/` if `availableTags.length === 0` |
| Types into autocomplete (`placeholder="Search tags…"`) | `tagSearchQuery` filters `availableTags` client-side via `t.name.toLowerCase().includes(...)` |
| Clicks a result in the list | `addTag(annotation, tag.name)` optimistically appends `{ id: 0, name, count: 1 }` to local `annotation.tags`, closes dropdown |
| (no UI feedback during request) | `POST /api/v1/annotate/add_tag/` with `{ annotation_id, tag_name }` → server `get_or_create(Tags, name=tag_name)` → appends to `annotation.tags` |
| Chip list reconciles on response | Server returns updated `tags`; client swaps `annotation.tags = data.tags` |
| Sees `Failed to add tag.` for 3s on error | Catch reverts to `prevTags`, sets `tagError[annotation.id]`, clears after 3000 ms |

## Flow — group tag graph

| User sees / does | Wire / server |
|---|---|
| Lands on group page | (optional viz mount) `GET /api/v1/grouptaggraph/<group_id>/` |
| Waits for chart to render | Server merges media + annotation tag counts via `tag_graph` |
| Sees bar chart / chip list of tags by count | Response `{ nodes: [{ id, name, value }, …], links }` rendered client-side |

## Rename & delete UX

**Rename:** **Status: not implemented.** `TagsViewSet` does not include `UpdateModelMixin`, no custom `@action` exposes a rename, and no UI surface (`EditAnnotationModal`, `EditMediaModal`, `AnnotationViewer`, `SearchSort`) exposes a "rename tag" affordance. Renaming a tag today requires a direct DB edit (or Django admin if `Tags` is registered there).

**Delete:** **Status: not implemented as a tag-management action.** `TagsViewSet` does not include `DestroyModelMixin`. The remove-tag endpoints (`annotate/remove_tag`, `archive/remove_tag`) only detach a tag from a single row's M2M — they do not delete the `Tags` row itself. No UI deletes the underlying `Tags` row.

**Cascade behavior if a `Tags` row is deleted (e.g. via admin or shell):** both `Annotation.tags` and `MediaStore.tags` are declared as `models.ManyToManyField("common.Tags", ...)` (`api/papadapi/annotate/models.py:79`, `api/papadapi/archive/models.py:70`) with **no explicit `through=` table**. Django auto-generates the through model with `ForeignKey(..., on_delete=CASCADE)` on both sides. Deleting a `Tags` row therefore **silently removes every M2M relation** to it from every annotation and every media item — no signal fires, no audit trail, no UI notification. `Tags` has no `pre_delete`/`post_delete` receivers (verified — `common/signals.py` does not exist; `common/models.py` only registers a `post_save` for `Group`).

**Confirmation UX recommendation:** even once rename/delete endpoints exist, neither destination surface has a "this affects N media + M annotations" preview today. A safe rollout would compute `MediaStore.tags.filter(id=tag_id).count() + Annotation.tags.filter(id=tag_id).count()` as `tag_graph` counts and show it before confirm. Rename also needs duplicate-name handling because `Tags.name` is unique (see Gotchas).

## Gotchas

- **A tag name exists once** — `find_tags` stores it without outer spaces and in lower case, and the database refuses a second row with that name. Make tags through `find_tags`: a direct `Tags.objects.create` can store "Fieldwork" beside "fieldwork".
- **`Tags.count` is denormalized but not updated by signals** in current code — the authoritative count comes from `tag_graph`. Don't read `Tags.count` and expect it to be current.
- **Add/remove endpoints are POST, not PATCH** — they're action endpoints, not REST CRUD. Status codes are 201/200 not 204.
- **Tags M2M is shared between MediaStore and Annotation** — renaming or deleting a tag affects both surfaces. No cascading clean-up of unused tags; if usage drops to zero the row remains.
- **i18n — tag UI strings are hardcoded English, not routed through paraglide `m.*()`**:
  - `AnnotationViewer.svelte:353` — `aria-label="Remove tag {tag.name}"` (hardcoded)
  - `AnnotationViewer.svelte:363` — `aria-label="Add tag"` (hardcoded)
  - `AnnotationViewer.svelte:371` — `placeholder="Search tags…"` (hardcoded)
  - `AnnotationViewer.svelte` loading state (~L378) — `Loading…` (hardcoded)
  - `AnnotationViewer.svelte` empty state (~L391) — `No tags found` (hardcoded)
  - `AnnotationViewer.svelte:206` — error toast `'Could not load tags.'` (hardcoded)
  - `AnnotationViewer.svelte:224` — error toast `'Failed to add tag.'` (hardcoded)
  - `AnnotationViewer.svelte:239` — error toast `'Failed to remove tag.'` (hardcoded)
  - No `m.*` call appears anywhere in `AnnotationViewer.svelte` or in `EditAnnotationModal.svelte`'s tag block — every user-visible tag string is currently a literal and must be migrated to paraglide before shipping non-English locales.

---
_Doc-vs-code audit: 2026-05-15 — rename/delete behavior documented; Flow migrated; i18n row added._
