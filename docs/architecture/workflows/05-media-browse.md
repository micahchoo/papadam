# 05 — Media browse & search

Browsing media within a group, filtering by tags / text / collection scope, paginating, and copying media into another group.

## Frontend

| Surface | File | Role |
|---|---|---|
| Route | `ui/src/routes/groups/[id]/+page.svelte` | Lists media for current group; binds SearchSort filters |
| Component | `ui/src/lib/components/SearchSort.svelte` | Search box, tag chips, sort dropdown — emits filter params back to the route |
| Route | `ui/src/routes/annotations/+page.svelte` | Cross-group annotation browser (uses `groups.list()` + `annotations` endpoints) |
| API client | `ui/src/lib/api.ts` `archive.list`, `archive.get`, `archive.create`, `archive.update`, `archive.delete` | Paginated list with `searchFrom`, `searchWhere`, `searchCollections`, `searchTags`; CRUD on individual media. NOTE: no `archive.copy` exists. |
| Store | `ui/src/lib/stores.ts` `groupMediaList`, `selectedGroupMedia` | Populated by route load; consumed by SearchSort & UploadMediaModal |

`SearchSort` filters client-side over `groupMediaList` for tag intersect, but pagination + text search are server-side via `archive.list({ … })` query params.

## Backend

| Endpoint | View | Notes |
|---|---|---|
| `GET /api/v1/archive/` | `MediaStoreUpdateSet.list` | Paginated; query params: `searchFrom`, `searchWhere`, `searchCollections`, `searchTags`, `order` (`newest`; without it the oldest come first), `page`, `page_size` |
| `GET /api/v1/archive/<uuid>/` | `MediaStoreUpdateSet.retrieve` | Single media item |
| `PATCH /api/v1/archive/<uuid>/` | `MediaStoreUpdateSet.update` | Edit metadata (name, description, tags) |
| `DELETE /api/v1/archive/<uuid>/` | `MediaStoreUpdateSet.destroy` | Soft-delete via `is_delete=True` |
| `PUT /api/v1/archive/copy/<uuid>/` | `MediaStoreCopySet.update` | Copy media to a different group (UpdateModelMixin — not `create`) |
| `POST /api/v1/archive/add_tag/` | `MediaStoreAddTag` | M2M tag mutation |
| `POST /api/v1/archive/remove_tag/` | `MediaStoreRemoveTag` | — |
| Pagination | `papadapi.common.serializers.CustomPageNumberPagination` | `page_size_query_param='page_size'` |

## Flow — browse + filter

| User sees / does | Wire / server |
|---|---|
| Navigates to `/groups/[id]` | `groups.get(groupId)` + `archive.list({ searchFrom: 'selected_collections', searchCollections: <id>, order: 'newest' })`; without a network a kept collection comes from the addresses that `keep.ts` saved |
| Sees collection header + media grid; "Loading..." until resolved | `selectedGroup.set(...)`, `groupMediaList.set(results)`, `hasMore = next !== null` |
| Types in SearchSort `placeholder="Search..."` (or `"Search annotations..."`) | Client-side filter over `groupMediaList` (tag intersect / fuzzy name); when `searchTarget==='annotations'`, debounced `annotations.list({ search, group })` |
| Chooses sort dropdown ("Newest to Oldest" / "Oldest to Newest" / "Name Ascending" / "Name Descending") | Newest / oldest: when not all recordings are here, asks page 1 again in that order (`order=newest`, or without `order`). By name: sorts only the recordings that are here — no server call |
| Clicks "Load More" | `archive.list({ ..., page: currentPage+1 })` → appends to `groupMediaList` |
| Load-more fails: sees `"Failed to load more — tap to retry"` | `loadMoreError` set; retry handler re-issues the same request |

## Flow — copy to another group

| User sees / does | Wire / server |
|---|---|
| No user-facing button exists. `ui/src/lib/api.ts` exposes no `archive.copy` helper (only `list`, `get`, `create`, `update`, `delete`). | `MediaStoreCopySet` is reachable only by direct API call: `PUT /api/v1/archive/copy/<uuid>/` with body `{ to_group, extra_group_response?, copy_tags?, copy_annotations? }` |
| (Admin API caller) issues PUT with `copy_annotations: false` (default) | `MediaStoreCopySet.update` (`api/papadapi/archive/views.py:284`) clones row via `MediaStore.objects.get(...); m.pk=None; m._state.adding=True; m.group=group_to; m.uuid=uuid.uuid4(); m.save()`. Annotations stay attached to the original `media_uuid` under the source group. |
| (Admin API caller) issues PUT with `copy_annotations: true` | Same row clone, then `media_copied.send(sender=..., old_uuid, new_uuid)` signal fires for downstream annotation duplication. Default is **off**. |

## Gotchas

- **Soft delete (`is_delete=True`) is the default delete** — rows are not physically removed; the listing queryset filters them out. Hard-delete is admin-only via Django admin.
- **Copy-to-group does not warn the user about annotation orphaning.** `MediaStoreCopySet.update` (`api/papadapi/archive/views.py:284`) clones the MediaStore row into the target group; annotations only follow if the caller sets `copy_annotations: true` (default `false`). With the default, annotations stay attached to the source media_uuid under the source group, becoming orphans visible only to source-group members on the source media (NOT on the copy). **Status:** API only — no user surface. `ui/src/lib/api.ts` has no `archive.copy` helper, and no component in `ui/src/lib/components/` or route under `ui/src/routes/` renders a "copy to group" / "duplicate" button. Recommend: when this action gets a frontend surface, gate it behind a confirmation modal with explicit "Annotations will NOT be copied unless you opt in" warning, and bind the `copy_annotations` checkbox visibly.
- **`extra_group_response` defaults `list`** — see media-upload.md.
- **`searchFrom='selected_collections'` is a magic string** — typos give an empty list, no error. Worth a TypeScript literal union.
- **Tags are M2M shared across MediaStore + Annotation** — renaming a tag affects both.
- **User-visible strings in the browse surface are hardcoded — not routed through paraglide `m.*()`.** Audit of search/sort + group page strings:

  | String (rendered) | File:line | Status |
  |---|---|---|
  | `"Search..."` (input placeholder) | `ui/src/lib/components/SearchSort.svelte:148` | hardcoded |
  | `"Search annotations..."` (input placeholder, alt) | `ui/src/lib/components/SearchSort.svelte:148` | hardcoded |
  | `"Media"` (target tab) | `ui/src/lib/components/SearchSort.svelte:128` | hardcoded |
  | `"Annotations"` (target tab) | `ui/src/lib/components/SearchSort.svelte:132` | hardcoded |
  | `"Name"`, `"Tags"` (searchBy options) | `ui/src/lib/components/SearchSort.svelte:142-143` | hardcoded |
  | `"All"`, `"Audio"`, `"Video"`, `"Image"` (mediaType options) | `ui/src/lib/components/SearchSort.svelte:163-166` | hardcoded |
  | `"Newest to Oldest"`, `"Oldest to Newest"`, `"Name Ascending"`, `"Name Descending"` | `ui/src/lib/components/SearchSort.svelte:176-179` | hardcoded |
  | `"View media"` (anno-result link) | `ui/src/lib/components/SearchSort.svelte:208` | hardcoded |
  | `"Failed to search annotations."` | `ui/src/lib/components/SearchSort.svelte` (catch block) | hardcoded |
  | `"Loading..."` | `ui/src/routes/groups/[id]/+page.svelte:87` | hardcoded |
  | `"Upload Media"` button | `ui/src/routes/groups/[id]/+page.svelte:101` | hardcoded (note: `m.upload_title` exists as `"Upload Media"` in `ui/messages/en.json:23` but is not used here) |
  | `"Exporting..."` / `"Export"` | `ui/src/routes/groups/[id]/+page.svelte:108` | hardcoded |
  | `"Export requested — check Settings for status."` | `ui/src/routes/groups/[id]/+page.svelte:19` | hardcoded |
  | `"Failed to request export."` | `ui/src/routes/groups/[id]/+page.svelte:21` | hardcoded |
  | `"Failed to load collection."` | `ui/src/routes/groups/[id]/+page.svelte:51` | hardcoded |
  | `"Failed to load more — tap to retry"` | `ui/src/routes/groups/[id]/+page.svelte:71` | hardcoded |
  | `"Loading..."` / `"Load More"` | `ui/src/routes/groups/[id]/+page.svelte:190` | hardcoded |

  None of the SearchSort or browse-route strings import or call paraglide `m.*()`. Compare with `exhibits_*` and `collections_loading` keys in `ui/messages/en.json` which ARE wired in other routes. Add `media_search_placeholder`, `media_sort_*`, `media_type_*`, `media_load_more`, `media_export_*`, etc., and route through `m.*()`.

---
_Doc-vs-code audit: 2026-05-15 — copy-confirm gap documented; Flow migrated; i18n row added._
