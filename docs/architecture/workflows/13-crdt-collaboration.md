# 13 — CRDT collaboration (Y.js)

Real-time multi-user annotation editing and presence over a Y.js document keyed on `media_uuid`. The Y.js doc shadows the DB rows — DB is the system of record for search/API, the doc is the live state during collaboration and the offline cache.

## Topology

```
                            ┌───────────────────────────────┐
                            │   crdt/ container (Node)      │
[browser A] ─── ws ────────►│   y-websocket server.js       │
[browser B] ─── ws ────────►│                               │
                            │   when the last person leaves:│
                            │   PUT /api/v1/crdt/<uuid>/    │
                            │   (Bearer CRDT_SERVER_TOKEN)  │
                            └────────────┬──────────────────┘
                                         │
                                         ▼
                            ┌───────────────────────────────┐
                            │ Django api/papadapi/crdt/     │
                            │ YDocStateView                 │
                            │   GET → load YDocState row    │
                            │   PUT → upsert YDocState row  │
                            └───────────────────────────────┘
```

## Frontend

| Surface | File | Role |
|---|---|---|
| Library | `ui/src/lib/crdt.ts` | `openMediaDoc(uuid, opts)` returns `{ doc, annotations, metadata, persistence, destroy }`. Memoized registry per UUID. |
| Library | `ui/src/lib/crdt.ts` `addAnnotation`, `deleteAnnotation`, `getLiveAnnotations`, `onAnnotationsChange` | Annotation mutations through the Y.js doc |
| Library | `ui/src/lib/crdt.ts` `setAwarenessCursor`, `getAwarenessStates` | Awareness channel API exists in `crdt.ts` (and is exercised by `crdt.test.ts`), but **is not surfaced by any UI today** — no route or component calls it. |
| Persistence | `y-indexeddb` (`IndexeddbPersistence`) | Offline cache — survives page reload without network |
| Transport | `y-websocket` (`WebsocketProvider`) | Bidirectional sync; auth via `?token=<jwt>` |
| Config | `loadConfig()` provides `CRDT_URL` from `/config.json` | Bundle stays environment-agnostic |
| Page wiring | `ui/src/routes/groups/[id]/media/[slug]/+page.svelte` | Opens / destroys MediaDoc on mount/unmount. Does **not** broadcast `playbackPosition` or any other awareness state today — awareness is plumbed but unused. |

## Backend — y-websocket container

| File | Role |
|---|---|
| `crdt/src/index.ts` | y-websocket Node server; asks Django at each connection if the person may edit the recording; loads doc state from Django on first client; saves it when the last client leaves |
| `crdt/Dockerfile` | Container image (always-on per `deploy/docker-compose.yml`) |
| Who may enter | One question with the person's own token: `GET /api/v1/crdt/<uuid>/may-edit/`. 204 opens the document; every other answer refuses. Asked **once, at connection**: a person who loses their role keeps reading and writing until they disconnect |
| Auth | Server holds `CRDT_SERVER_TOKEN` (shared secret) for its calls back to Django |

## Backend — Django persistence bridge

| Endpoint | View | Notes |
|---|---|---|
| `GET /api/v1/crdt/<media_uuid>/` | `papadapi.crdt.views.YDocStateView.get` | Returns base64-encoded `state_vector`; 404 if no row yet |
| `PUT /api/v1/crdt/<media_uuid>/` | `YDocStateView.put` | Upserts; body `{ state_vector: <base64> }` |
| `GET /api/v1/crdt/<media_uuid>/may-edit/` | `MayEditView.get` | 204 for a contributor or keeper of the recording's collection (`user_can_access_group`, not safe). 403 for a listener or an outsider, also when the recording is public; 404 if it is removed or unknown. User JWT only |
| Rule for a person | `_check_person` | Read: `user_can_read`. Write: the same rule as `may-edit`. The CRDT server passes with its token |
| Auth | `CrdtServerTokenAuthentication` then `JWTAuthentication` | Static shared-secret first; if not the CRDT server, falls through to normal JWT |
| Model | `papadapi.crdt.models.YDocState` | `media_uuid` (unique, indexed), `state_vector` (BinaryField), timestamps |

## Flow — opening a media doc

(NOTE: not wired today — awareness API exists in `crdt.ts` but the media route does not call `openMediaDoc`; this section describes the wiring the library supports.)

| User sees / does | Wire / server |
|---|---|
| Navigates to a media page (page mount) | `openMediaDoc(mediaUuid, { wsUrl, token, userId, username })` invoked |
| (no visible signal — silent registry lookup) | Registry hit → return existing `MediaDoc` (ref-counted). Registry miss → `new Y.Doc()`, `new IndexeddbPersistence(...)` (rehydrate local state), `new WebsocketProvider(wsUrl, mediaUuid, doc, { params: { token } })` |
| (page renders annotations from rehydrated doc) | `crdt container` opens room `<mediaUuid>`: if no in-memory doc, `GET /api/v1/crdt/<uuid>/` → seed Y.Doc from base64 `state_vector`; then forwards awareness + updates between clients |

## Flow — persisting

| User sees / does | Wire / server |
|---|---|
| Last person leaves the document (no visible signal) | `crdt container` sees the last client leave: `encodeStateAsUpdate(doc)` → base64 |
| (no visible signal) | `PUT /api/v1/crdt/<uuid>/` with `Authorization: Bearer <CRDT_SERVER_TOKEN>` |
| (no visible signal) | Django `YDocStateView.put` → `get_or_create` + update `state_vector` |

## Flow — offline read/write

(NOTE: not wired today — awareness API exists in `crdt.ts` but the media route does not call `openMediaDoc`; the IDB cache path described here is what the library supports when wired.)

| User sees / does | Wire / server |
|---|---|
| Loses network; opens / continues a media page | `IndexeddbPersistence` hydrates last-known doc state from IDB |
| Edits an annotation while offline (no indicator shown) | Local edits append to the Y.Doc; `WebsocketProvider` queues; no socket traffic |
| Network returns (no visible signal) | `WebsocketProvider` reconnects, syncs queued updates; `crdt container` merges and eventually persists to Django |

## Connection state UX

The y-websocket `WebsocketProvider` emits a `status` event with payload `{ status: 'connected' | 'disconnected' | 'connecting' }` — three transport states the user could be in.

| Transport state | What the user sees TODAY |
|---|---|
| Connected | nothing — no indicator |
| Disconnected | nothing — no indicator |
| Reconnecting | nothing — no indicator |

Implications: a user can edit annotations during a disconnect and not realize their changes are local-only. `IndexeddbPersistence` catches them, but they don't reach peers until reconnect, and there is no visible reconciliation moment when the socket comes back. The page route does not even open a `MediaDoc` today, so even the IDB-cache path is dormant for end users — annotations flow exclusively through REST.

**Status:** not implemented — no connection-state indicator. No `provider.on('status', ...)` listener exists in `ui/`; the route surfaces no "Reconnecting…", "Offline", or "Synced" badge.

## Gotchas

- **`CrdtServerTokenAuthentication` is a static shared secret in Django settings** — leaks of `CRDT_SERVER_TOKEN` give attacker full read/write to any media's state. Rotate via env var; don't commit.
- **State is binary; do NOT diff or partially merge in SQL** — the `state_vector` is opaque; CRDT semantics live in Y.js.
- **Edit-flow mismatch**: `addAnnotation` and `deleteAnnotation` both write to the doc AND the DB (separate code paths). Edits today only write to the DB — see `07-annotation-crud.md` gotchas.
- **Document registry is module-level** — tests must `destroy()` to avoid cross-test cache pollution (see `crdt.test.ts`).
- **CRDT container restart loses in-memory rooms** — the server saves only when the last person leaves, not on shutdown. A restart loses what was written since the document was opened, unless a client still has it in IndexedDB.
- **`y-websocket` does NO server-side validation of doc contents** — a malicious authed user can corrupt the doc. Acceptable while all writers are trusted; revisit before allowing untrusted collaborators.
- **Awareness layer is wired, not surfaced** — `crdt.ts` exposes `setAwarenessCursor` and `getAwarenessStates`, but no route or component calls them. There is no peer-cursor, presence-indicator, or shared-playhead UI today. Any design that assumes presence ships needs an implementation task first.
- **i18n:** none — no user-visible CRDT status strings exist today. There are no entries in `ui/messages/en.json` for reconnect/offline/connection/disconnected, and no `m.*()` callsites for connection-state copy. Any future connection-state indicator must add paraglide messages before being wired.

---
_Doc-vs-code audit: 2026-05-15 — awareness UI claims removed; awareness API exists in `ui/src/lib/crdt.ts` but no UI consumer._
_Doc-vs-code audit: 2026-05-15 — connection-state UX gap documented; Flow sections migrated; i18n row added._
