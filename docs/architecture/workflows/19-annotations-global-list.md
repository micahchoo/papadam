# 19 — Annotations global list (cross-group)

**Status:** partial — route exists but no documented design intent

Cross-group browser at `/annotations`. Lists every annotation the caller is permitted to see across all collections, with text/type/collection filters and offset pagination. Sister of `05-media-browse.md` for the annotation half of the corpus. See `07-annotation-crud.md` for the lifecycle and the orphan-state gotcha that surfaces exclusively here.

## Frontend

| Surface | File | Role |
|---|---|---|
| Route | `ui/src/routes/annotations/+page.svelte` | Cross-group annotation browser. Holds `filterGroup`, `filterSearch`, `filterType`, `currentPage` reactive state. Debounced 400 ms on text input. |
| API client | `ui/src/lib/api.ts:406-413` `annotations.list` | `GET /api/v1/annotate/` with `{ group?, search?, searchWhere?, searchFrom?, page? }` query params. |
| API client | `ui/src/lib/api.ts` `groups.list` | Fed into the `Collection` `<select>` to enumerate filter options. Called once on mount alongside the first page of annotations (`Promise.all`). |
| Store (read-only) | `ui/src/lib/stores.ts` `dateLocale` | Localises `created_at` rendering on each annotation card. |

No store writes — `annotationList`, `groupList`, `hasMore`, `loading`, `loadingMore`, `error`, `currentPage`, `filterGroup`, `filterSearch`, `filterType` are all route-local Svelte 5 `$state`. The route does not subscribe to `groupMediaList`, `selectedGroupMedia`, or any CRDT doc — every annotation comes from REST. Live edits in other tabs do NOT propagate here until the user re-filters or hard-reloads (consistent with the stale-view contract in `07-annotation-crud.md`).

## Backend

| Endpoint | View | Notes |
|---|---|---|
| `GET /api/v1/annotate/` | `AnnotationCreateSet.list` (DRF `ListModelMixin`) | Registered at `api/papadapi/urls.py:74` as `r"annotate"`. Reuses `AnnotationCreateSet.get_queryset` — the same queryset that powers the create-time search; no dedicated global-list view. |
| Permission | `IsAnnotateCreateOrReadOnly` | Read is open to authenticated and anonymous users; the visibility narrowing lives entirely in the queryset, not the permission class. |
| Pagination | `CustomPageNumberPagination` | Page-number style; `?page=N`. Response shape: `{ count, next, previous, results }`. `hasMore = next !== null`. |
| Group scoping | `papadapi.common.functions.build_group_filter` (`api/papadapi/common/functions.py:45`) | Composes the `Q(group__in=…)` filter used by both archive and annotation list views. |

`AnnotationCreateSet.get_queryset` (`api/papadapi/annotate/views.py:53`) composes:

1. Optional text predicate from `?search` × `?searchWhere∈{annotations,tags}` (default `annotations` → `Q(annotation_text__icontains=…)`).
2. Optional `?annotation_type=text|image|audio|video|media_ref` predicate.
3. `build_group_filter(user, search_from, search_collections, group_param=?group)` for visibility.
4. AND with `Q(is_delete=False)`, distinct, ordered by `created_at`.

`build_group_filter`'s `?group=<id>` branch (line 82) **double-gates** on `group__in=Groups.users(user)` — supplying a group id the user is not a member of returns an empty set, not a 403. With no `searchFrom` / `searchCollections` / `group` params (the default request this route issues on mount), authenticated users fall through to the line-90 fallback (public ∪ my-groups); anonymous users get public-only (line 66).

## Flow — browse all annotations

| User sees / does | Wire / server |
|---|---|
| Navigates to `/annotations`. Header reads `"Annotations"` (h1 + `<title>`). | `onMount`: parse `?page` from URL → `currentPage`. Fire `Promise.all([annotations.list({ page }), groups.list()])` → `GET /api/v1/annotate/?page=1` + `GET /api/v1/groups/`. |
| Sees `"Loading annotations..."` until both resolve. On failure: `"Failed to load annotations."` + a `"Retry"` button. | `loading=true` initially; catch sets `error`; `finally` flips `loading=false`. `retryLoad()` clears error and calls `fetchAnnotations(true)`. |
| Sees the filter row: `"Search"` input (placeholder `"Search annotations..."`), `"Collection"` select (default `"All collections"`, then one option per `groups.list()` result), `"Type"` select (`"All types"` / `"Text"` / `"Image"` / `"Audio"` / `"Video"` / `"Media Ref"`). | `groupList` populates the Collection select. `filterGroup=0` is the sentinel for "no filter" — only non-zero values are sent as `group=<id>`. `filterType=''` is the sentinel for "any type". |
| Types in the search box. | `handleSearchInput` clears any pending timer and schedules `fetchAnnotations(true)` after 400 ms. `reset=true` zeros `currentPage`, empties `annotationList`, and re-requests page 1 with `{ page, group?, search?, annotation_type? }`. |
| Changes Collection or Type select. | `handleFilterChange` → `fetchAnnotations(true)` immediately (no debounce). |
| Each row renders: line-clamped `annotation_text` (or `"(no text)"` when blank — common for `image`/`audio`/`video` types), a coloured type badge (`text`/`image`/`audio`/`video`/`media_ref` → tailwind palette via `typeBadgeClass`), up to 4 tag chips, the creator's `username` (or `"Unknown"` if `created_by` is null), the localised `created_at` date, and a `"View media"` link. | Server returns `AnnotationSerializer` payload. Card link target: `href="/groups/{anno.group}/media/{anno.media_reference_id}"`. |
| Empty result: `"No annotations found."` | `annotationList.length === 0` after `loading=false`. |
| Clicks `"Load More"` (label flips to `"Loading..."` while in-flight). | `loadMore()` increments `currentPage`, calls `fetchAnnotations(false)`. `reset=false` appends `resp.data.results` to the existing list rather than replacing. `hasMore = resp.data.next !== null`. |
| Clicks `"View media"` on a card. | Browser navigates to `/groups/<group-id>/media/<media-uuid>`. For non-orphan rows this loads the parent media + scrolls/highlights the annotation (handled by the media route). For orphan rows where `anno.group === null`, see Gotchas. |

## Gotchas

- **Orphan annotations leak into this list and dead-end the user.** Full mechanism in [`07-annotation-crud.md > Orphan annotation state`](07-annotation-crud.md#orphan-annotation-state). Summary: `Annotation.compute_group_id` returns `None` when the target `MediaStore` is gone; `AnnotationCreateSet.list` does NOT filter `group__isnull=True`; the default mount request omits `searchFrom`/`searchCollections`/`group`, so `build_group_filter`'s fallback branch returns rows without scrubbing orphans. Clicking the card builds `href="/groups/null/media/<uuid>"` and the `[id]` param is treated as the literal string `"null"`. Fix candidates: (a) add `.exclude(group__isnull=True)` in the annotation list queryset; (b) render orphan cards without a `View media` link and surface a `"Media deleted"` chip; (c) hard-delete annotations in the same transaction as `MediaStore.delete()`.
- **Cross-group permission is queryset-only, never response-coded.** Supplying `?group=<id>` for a group the caller does not belong to returns `{ results: [] }`, not 403. UI today never inspects the `count` for the "you asked for X but got Y" case — a private group filter looks identical to "no annotations in this group" or "filter typo." Worth surfacing distinct copy if/when the surface gets a "shared with me" tab.
- **Anonymous users see only `is_public=True && is_active=True` groups' annotations.** `build_group_filter:56-66` resolves the anonymous branch to `public_q`. The `Collection` select still calls `groups.list()`, which for anonymous callers should return the same public set — but the UI does not guard against an authenticated user logging out mid-session: stale `groupList` could offer collections the user can no longer query, and selecting one silently yields an empty list (same as the cross-group case above).
- **Pagination is offset, not cursor.** `?page=N`. Concurrent inserts/deletes shift rows across page boundaries; "Load More" can therefore duplicate or skip rows during heavy collaboration. The route does NOT dedupe by `uuid` when appending. Low-rate annotation creation makes this rare in practice; the contract is still wrong.
- **Filter state is not URL-synced.** `currentPage` is read from `?page` on mount, but `filterGroup`/`filterSearch`/`filterType` are not. Sharing a deep link, refreshing after applying filters, or browser-back from a media page all drop the filter set. The `?page` half is half-done.
- **Search box is a substring `icontains` over `annotation_text` only.** `searchWhere` defaults to `"annotations"` server-side; this route never sets `searchWhere=tags`, so tag-text matches are unreachable from here even though `SearchSort.svelte` exposes a `searchBy=Tags` option elsewhere. Inconsistent surface.
- **i18n: every user-visible string on this route is hardcoded English.** Concrete inventory:

  | String (rendered) | File:line | Status |
  |---|---|---|
  | `"Annotations"` (h1 + `<title>`) | `ui/src/routes/annotations/+page.svelte:111,116` | hardcoded (note: `nav_annotations: "Annotations"` exists in `ui/messages/en.json:5` but is not imported here) |
  | `"Search"` (label) | `ui/src/routes/annotations/+page.svelte:122` | hardcoded |
  | `"Search annotations..."` (placeholder) | `ui/src/routes/annotations/+page.svelte:127` | hardcoded |
  | `"Collection"` (label) | `ui/src/routes/annotations/+page.svelte:134` | hardcoded |
  | `"All collections"` (default option) | `ui/src/routes/annotations/+page.svelte:140` | hardcoded |
  | `"Type"` (label) | `ui/src/routes/annotations/+page.svelte:146` | hardcoded |
  | `"All types"` / `"Text"` / `"Image"` / `"Audio"` / `"Video"` / `"Media Ref"` (options) | `ui/src/routes/annotations/+page.svelte:152-157` | hardcoded |
  | `"Failed to load annotations."` (error) | `ui/src/routes/annotations/+page.svelte:39,77` | hardcoded |
  | `"Retry"` (button) | `ui/src/routes/annotations/+page.svelte:167` | hardcoded |
  | `"Loading annotations..."` | `ui/src/routes/annotations/+page.svelte:171` | hardcoded |
  | `"No annotations found."` | `ui/src/routes/annotations/+page.svelte:173` | hardcoded |
  | `"(no text)"` (empty-body fallback) | `ui/src/routes/annotations/+page.svelte:181` | hardcoded |
  | `"Unknown"` (missing creator) | `ui/src/routes/annotations/+page.svelte:198` | hardcoded |
  | `"View media"` (link label) | `ui/src/routes/annotations/+page.svelte:209` | hardcoded |
  | `"Loading..."` / `"Load More"` | `ui/src/routes/annotations/+page.svelte:222` | hardcoded |

  None of the type-option labels (`Text`/`Image`/`Audio`/`Video`/`Media Ref`) are wired through paraglide either, even though they collide verbatim with the `SearchSort.svelte` strings flagged in `05-media-browse.md`. Worth a single `m.annotation_type_*()` family shared by both surfaces.

---
_Doc-vs-code audit: 2026-05-15 — new doc for previously-undocumented existing route._
