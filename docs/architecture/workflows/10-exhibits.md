# 10 — Exhibits (curated reorderable block sequences)

An Exhibit is a curated ordered list of "blocks" — each block points at either a MediaStore item or an Annotation, with a caption. Used for storytelling / published pages over the archive.

## Frontend

| Surface | File | Role |
|---|---|---|
| Route | `ui/src/routes/exhibits/+page.svelte` | Paginated list (`exhibits.list()`); create form (`exhibits.create()`) |
| Route | `ui/src/routes/exhibits/[uuid]/+page.svelte` | Public read view; resolves each block's media via `archive.get(block.media_uuid)` |
| Route | `ui/src/routes/exhibits/[uuid]/edit/+page.svelte` | Block editor: add (`exhibits.blocks.create`), delete (`exhibits.blocks.delete`), reorder (`exhibits.blocks.reorder`), patch exhibit meta (`exhibits.update`), delete exhibit (`exhibits.delete`); also uses `archive.list` to pick media |
| API client | `ui/src/lib/api.ts` `exhibits` | `list`, `get`, `create`, `update`, `delete`, nested `blocks.{create,delete,reorder}` |

## Backend

| Endpoint | View | Notes |
|---|---|---|
| `GET /api/v1/exhibit/` | `papadapi.exhibit.views.ExhibitViewSet.list` | Paginated; respects `is_public` for unauth users |
| `POST /api/v1/exhibit/` | `ExhibitViewSet.create` | Body: `{ title, description, group, is_public }` |
| `GET /api/v1/exhibit/<uuid>/` | `ExhibitViewSet.retrieve` | Includes nested blocks ordered by `order` |
| `PATCH /api/v1/exhibit/<uuid>/` | `ExhibitViewSet.partial_update` | — |
| `DELETE /api/v1/exhibit/<uuid>/` | `ExhibitViewSet.destroy` | Cascades to blocks |
| `POST /api/v1/exhibit/<uuid>/blocks/` | `ExhibitBlockViewSet.create` (nested router) | Body: `{ block_type, media_uuid | annotation_uuid, caption, order }` |
| `DELETE /api/v1/exhibit/<uuid>/blocks/<id>/` | `ExhibitBlockViewSet.destroy` | — |
| `POST /api/v1/exhibit/<uuid>/blocks/reorder/` | custom action | Body: `{ block_ids: number[] }` — sets each block's order to its index |
| Models | `papadapi.exhibit.models.Exhibit`, `ExhibitBlock` | Exhibit: uuid, title, description, group FK, created_by FK, is_public. Block: exhibit FK, block_type ∈ {media, annotation}, media_uuid / annotation_uuid (one set), caption, order |

`ExhibitBlock` does NOT FK the target — it stores raw UUIDs. Clients resolve via `archive.get` / annotation endpoints separately.

## Flow — render an exhibit

| User sees / does | Wire / server |
|---|---|
| Lands on `/exhibits/[uuid]`; sees "Loading exhibit…" gate | Browser fires `exhibits.get(uuid)` → `GET /api/v1/exhibit/<uuid>/` |
| (still on loader) | Server returns exhibit + nested blocks (`ExhibitSerializer`) |
| (still on loader) | Client `Promise.all(blocks.map(...))` fans out: `archive.get(media_uuid)` → `GET /api/v1/archive/<uuid>/` per media block, `annotations.get(annotation_uuid)` → `GET /api/v1/annotation/<uuid>/` per annotation block (browser cap ≈ 6 concurrent per host) |
| Loader clears; full ordered list paints at once (heros + captions) | `loading=false` after **all** block fetches settle; no per-block streaming |

## Flow — anon viewer hits a private block

Scenario: an anonymous (logged-out) viewer lands on a **public** exhibit; one or more blocks reference media that belongs to a non-public group the viewer cannot see.

| User sees / does | Wire / server |
|---|---|
| Anon browser hits `/exhibits/[uuid]`; "Loading exhibit…" | `exhibits.get(uuid)` → `GET /api/v1/exhibit/<uuid>/` |
| (still on loader) | Server returns `200 OK`; payload includes **all** blocks. `ExhibitViewSet.get_queryset` filters exhibits by `is_public` for anon but does **not** filter blocks by target visibility |
| (still on loader) | Per block (parallel): `archive.get(media_uuid)` / `annotations.get(annotation_uuid)`. Server returns `403` / `404` for targets in private groups |
| (still on loader) | Each failed fetch is swallowed in `try/catch` (line 53–55) — no entry written to `mediaData` / `annoData` |
| Sees "Media not available (uuid: …)" or "Annotation not available (uuid: …)" placeholder per inaccessible block | Frontend renders `{:else}` branch using the raw `block.media_uuid` / `block.annotation_uuid` string |
| Sees the block's **caption** below the placeholder — even though the target itself is hidden | `{#if block.caption}` sits **outside** the media/annotation if/else; caption is unconditional client-side, and was unconditionally serialized server-side |

What the user sees per inaccessible block — exact markup from `ui/src/routes/exhibits/[uuid]/+page.svelte`:

- Media block (line 128):
  ```svelte
  <p class="text-sm text-gray-400">Media not available (uuid: {block.media_uuid})</p>
  ```
- Annotation block (lines 138–140):
  ```svelte
  <p class="text-sm text-gray-400">
      Annotation not available (uuid: {block.annotation_uuid})
  </p>
  ```

**The caption is still rendered.** The `{#if block.caption}` (lines 144–146) sits *outside* the `{#if media} … {:else} … {/if}` branch, so it fires regardless of whether the referenced target loaded:

```svelte
{#if block.caption}
    <p class="mt-3 text-sm italic text-gray-500">{block.caption}</p>
{/if}
```

Backend reality — `papadapi/exhibit/views.py`:

- `ExhibitViewSet.get_queryset` filters **exhibits** (anon sees only `is_public=True` exhibits) — but it does NOT filter **blocks** on the retrieved exhibit.
- `ExhibitViewSet.retrieve` returns the exhibit serialized via `ExhibitSerializer`, which includes every `ExhibitBlock` row regardless of the caller's access to the referenced `MediaStore` / `Annotation`.
- `blocks` action (line 81) does `ExhibitBlock.objects.filter(exhibit=exhibit)` with no visibility predicate on the target.

**Data-leak vector:** An exhibit author can write private metadata (subject names, internal notes, locations, anything quoted from a private record) into a block `caption` on a *public* exhibit. Anon viewers will see the caption even when the media/annotation itself is correctly hidden behind 403/404. The placeholder gives them the target's raw UUID too — useful for enumeration but not itself secret.

**Recommendation:** filter blocks server-side. Either (a) drop blocks whose target the caller cannot read before serializing (so neither the caption nor the UUID is exposed), or (b) blank the `caption` field on blocks whose target is inaccessible to the caller. Option (a) is preferable — the UUID enumeration vector closes as a side effect.

## Flow — reorder

| User sees / does | Wire / server |
|---|---|
| On `/exhibits/[uuid]/edit`, drag-drops a block to a new position | Local Svelte state reorders the `blocks` array immediately (optimistic) |
| Sees the new order render without spinner | Client fires `exhibits.blocks.reorder(uuid, blockIds)` → `POST /api/v1/exhibit/<uuid>/blocks/reorder/` with `{ block_ids: number[] }` |
| (no visible change on success) | Server iterates the array and `UPDATE`s each `ExhibitBlock.order = index` (O(N) writes, no transaction batching) — see Gotchas |
| (no visible change on success) | Server returns the updated list; client overwrites local state |

## Latency & rendering cliffs

- **Per-block fan-out, parallel but bounded.** `ui/src/routes/exhibits/[uuid]/+page.svelte` line 42 fires `Promise.all(ex.blocks.map(...))` — one `archive.get` per media block, one `annotations.get` per annotation block. For N=20 blocks that's ~20 concurrent requests; browsers cap at ~6 per origin, so requests 7+ serialize behind the first batch.
- **No per-block skeleton.** The route has a single top-level `{#if loading}` gate (line 76–79) showing "Loading exhibit…". There is no per-block `<li>` reservation; the list is built only after `Promise.all` resolves and `loading = false` (line 71).
- **Layout-shift behavior.** Because the entire list paints in one shot after all fetches settle, there is no mid-render CLS — but cold paint waits on the slowest of the N requests. Inaccessible blocks fall through to the `{:else}` placeholder, whose height differs from a resolved hero (no thumbnail, no description); reorders that swap an accessible and inaccessible block visibly resize the list.
- **Quantification.** At K=10 cold-cache blocks with median 200 ms / request and a 6-per-host cap: parallel batch 1 ≈ 200 ms (6 requests), batch 2 ≈ 200 ms (4 requests). Total cold paint ≈ 400 ms + exhibit GET. At K=20 it grows to ≈ 800 ms. The user stares at "Loading exhibit…" for that entire window — no progressive reveal.
- **Status:** partial — fan-out works but no skeleton, layout shift.

## Gotchas

- **Block targets are UUIDs, not FKs** — referential integrity is not enforced. Deleting the target media leaves a dangling block; `archive.get` will 404 and the UI must handle that.
- **`block_type` controls which UUID field is meaningful** — both `media_uuid` and `annotation_uuid` are nullable; client must check the discriminator.
- **Reorder is O(N) writes** — fine for small exhibits, but N=1000 will block the request. No bulk update via `UPDATE … FROM (VALUES …)` today.
- **`is_public` is on the exhibit, not on its blocks — captions leak across the visibility boundary.** A public exhibit can reference private media; the backend serializes every block on the exhibit regardless of the caller's access to its target. The frontend renders a "not available (uuid: …)" placeholder for the inaccessible target, but the block's `caption` is rendered unconditionally. An author can put private metadata into a public caption and anon viewers will see it. See **Flow — anon viewer hits a private block** above. **Fix:** filter blocks server-side in `ExhibitSerializer` / `ExhibitViewSet`, or blank the caption when the target is inaccessible — do not rely on the UI to scrub it.
- **Nested router under `exhibits/<uuid>/blocks/`** — see `api/papadapi/exhibit/urls.py`. Don't expect it via `router.urls`.
- **i18n: all exhibit-route copy is hardcoded English** — none of the user-visible strings on `ui/src/routes/exhibits/` route through paraglide `m.*()`. Concrete violations:

  | Surface | File:line | Current | Status |
  |---|---|---|---|
  | List loading | `ui/src/routes/exhibits/+page.svelte:155` | `"Loading exhibits..."` | hardcoded |
  | Detail loading | `ui/src/routes/exhibits/[uuid]/+page.svelte:78` | `"Loading exhibit…"` | hardcoded |
  | Detail error | `ui/src/routes/exhibits/[uuid]/+page.svelte:69, 82` | `"Exhibit not found or unavailable."` | hardcoded |
  | Private badge | `ui/src/routes/exhibits/[uuid]/+page.svelte:94` | `"Private"` | hardcoded |
  | Edit link | `ui/src/routes/exhibits/[uuid]/+page.svelte:103` | `"Edit"` | hardcoded |
  | Empty state | `ui/src/routes/exhibits/[uuid]/+page.svelte:109` | `"This exhibit has no blocks yet."` | hardcoded |
  | Player link | `ui/src/routes/exhibits/[uuid]/+page.svelte:125` | `"Open in player →"` | hardcoded |
  | Missing-media placeholder | `ui/src/routes/exhibits/[uuid]/+page.svelte:128` | `"Media not available (uuid: {block.media_uuid})"` | hardcoded |
  | Missing-annotation placeholder | `ui/src/routes/exhibits/[uuid]/+page.svelte:138–140` | `"Annotation not available (uuid: {block.annotation_uuid})"` | hardcoded |
  | Annotation fallback | `ui/src/routes/exhibits/[uuid]/+page.svelte:135` | `"(no text)"` | hardcoded |
  | Back link | `ui/src/routes/exhibits/[uuid]/+page.svelte:153` | `"← All Exhibits"` | hardcoded |

  All of the above must move to `m.*()` per the i18n rule. The two placeholder strings are doubly load-bearing — they're the *only* signal an anon viewer gets that a block exists but is hidden, so their wording is a UX boundary, not just localization debt.

---
_Doc-vs-code audit: 2026-05-15 — anon-viewer flow walked against `/exhibits/[uuid]/+page.svelte` and `exhibit/views.py`. Caption-vs-block visibility model documented._
_Doc-vs-code audit: 2026-05-15 — block fan-out latency documented; Flow sections migrated; i18n row added._
