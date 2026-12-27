# 14 — Offline & service worker (PWA)

Workbox-based service worker that precaches the SvelteKit shell, retries failed uploads when back online, and silently refreshes JWTs so the app survives flaky connectivity.

## Frontend

| Surface | File | Role |
|---|---|---|
| Service worker | `ui/src/service-worker.ts` | Precaching, routing strategies, BackgroundSync upload queue, JWT refresh, expired-auth notification |
| Auth store helpers | `ui/src/lib/api.ts` `syncTokensToIdb`, `clearTokensFromIdb` | Dual-write tokens to `localStorage` + IndexedDB `papadam-auth/tokens` so the SW can read them |
| Stores | `ui/src/lib/stores.ts` | The SW posts an "auth expired" message → page should react by clearing `currentUser` |

### Routes registered in the SW

- **Precache**: `[...build, ...files]` — SvelteKit build output + static files; offline-first shell.
- **`/api/v1/archive/` POST**: `NetworkOnly` + `BackgroundSyncPlugin('upload-queue')` — retries upload when the browser fires `sync`.
- **Other `/api/v1/…` GETs**: `StaleWhileRevalidate` (per current config) — instant render from cache, background refresh.
- **`/auth/jwt/*`**: `NetworkOnly` — never cache credentials.
- **HTML navigation**: `NetworkFirst` → fallback to precached `app.html`.

### Token refresh

| User sees / does | Wire / server |
|---|---|
| (queued upload retries silently when back online) | SW `onSync` fires → `refreshAccessToken()` reads `refresh_token` from IDB `papadam-auth/tokens` |
| (still nothing — invisible if successful) | `POST /auth/jwt/refresh/` body `{ refresh }` → 200 `{ access }` → `storeAccessToken(access)` to IDB |
| (still nothing) | queued requests replayed via `fetch(freshRequest)` with `Authorization: Bearer <fresh>` header |
| route changes to `/auth/login` (no toast, no copy) | on refresh failure: `notifyClientsAuthExpired()` → `client.postMessage({ type: 'AUTH_EXPIRED' })` to all clients |
| (login page shown — user must re-enter credentials) | `+layout.svelte` listener clears `localStorage` access/refresh, `clearTokensFromIdb()`, `currentUser.set(null)`, `goto('/auth/login')` |

Implementation source: `ui/src/service-worker.ts` `refreshAccessToken` / `notifyClientsAuthExpired`; client listener at `ui/src/routes/+layout.svelte` `handleSwMessage`.

## Offline degradation per flow

Behavior verified against `ui/src/service-worker.ts` route table. POST to `/api/v1/annotate/*` and `/api/v1/archive/*` use `NetworkOnly` + `BackgroundSyncPlugin('upload-queue')`. Other `/api/*` requests (incl. non-POST verbs) fall through to `NetworkFirst` with `api-cache` (24 h TTL, 100 entries). Media files (`.ts/.m3u8/.jpg/.mp4/…`) use `StaleWhileRevalidate` with `media-cache` (7 d TTL, 200 entries).

| Flow | Offline behavior | UI feedback |
|---|---|---|
| Upload (04) | `POST /api/v1/archive/` queued via `BackgroundSyncPlugin('upload-queue')`, replayed on `sync` event with fresh JWT | partial — "Pending uploads (N)" list + "Retry all" button in `UploadMediaModal.svelte` (only visible while modal open); no toast/notification once modal closes |
| Annotation create (07) | `POST /api/v1/annotate/` queued via same `upload-queue` BackgroundSync (route matcher includes `annotate/`) | not implemented — no UI surface lists queued annotation POSTs; user sees no confirmation it was captured |
| Annotation edit (07) | `PATCH /api/v1/annotate/<uuid>/` — falls through to default `NetworkFirst` (no BackgroundSync route for PATCH); offline → cache miss → fetch rejects | not implemented — error bubbles up to caller; no offline-aware messaging |
| Annotation delete (07) | `DELETE /api/v1/annotate/<uuid>/` — same as edit, no BackgroundSync route; rejects offline | not implemented — caller-handled error only |
| Annotation reply (08) | `POST /api/v1/annotate/` (reply is a child annotation POST) → same BackgroundSync queue as create | not implemented — same gap as annotation create |
| Media playback (06) | HLS `.m3u8` + `.ts` segments served from `media-cache` if previously fetched (7-day LRU); never-played media fails | partial — HLS.js surfaces a load error if segments missing; no "offline" framing |
| Exhibits browse (10) | `GET /api/v1/exhibits/*` → `NetworkFirst` `api-cache` returns last cached payload if seen, else fails | not implemented — no cached/offline indicator on the exhibit list |
| UIConfig load (02) | `GET /api/v1/uiconfig/` → `NetworkFirst` `api-cache`; cached layout mounts if previously fetched (24 h TTL) | not implemented — no indicator when layout came from cache vs network |
| Auth refresh (01) | SW intercepts 401, calls `/auth/jwt/refresh/` (`NetworkOnly`, never cached); transparent on success | invisible on success; on failure: `postMessage({ type: 'AUTH_EXPIRED' })` → silent redirect to `/auth/login` (no toast copy) |

## Backend

The service worker doesn't talk to a dedicated backend endpoint — it just relays through to existing ones (`/auth/jwt/refresh/`, `/api/v1/archive/`, etc.). The backend is unaware that the request was offline-queued or auth-refreshed transparently.

| Endpoint touched by SW | Notes |
|---|---|
| `POST /auth/jwt/refresh/` | Token rotation — see 01-authentication.md |
| `POST /api/v1/archive/` | Upload retry target — see 04-media-upload.md |

## Gotchas

- **IndexedDB schema is hand-managed** (`AUTH_DB='papadam-auth'`, `AUTH_STORE='tokens'`). Bumping the version requires a migration in `openAuthDb`; otherwise old browsers break silently.
- **BackgroundSync is best-effort** — browsers may not fire the sync event for hours. UI cannot promise "your upload is queued and will land" without a separate confirmation surface.
- **Stale-while-revalidate on archive GETs** can show stale media metadata after another user edits it. Acceptable for archives; not for moderation actions.
- **Auth refresh races**: two parallel 401s can trigger two refresh attempts. The SW doesn't lock — most refresh implementations are idempotent enough, but a refresh-token rotation policy that invalidates the previous refresh on use will break this.
- **Service worker scope is `/`** (whole site). Anything not explicitly routed falls into the `NetworkFirst` HTML strategy — including unrelated subpaths.
- **Dev mode**: Vite hot reload conflicts with the SW. `service-worker.ts` typically registers only in prod builds; verify before testing offline locally.
- **i18n**: user-visible strings the SW path touches are NOT routed through paraglide `m.*()`:
  - `UploadMediaModal.svelte` queued-upload UI: `"Pending uploads (N)"`, `"Retry all"`, `"Discard"`, `"Submit"` — hardcoded English (flagged).
  - `AUTH_EXPIRED` client listener (`+layout.svelte` `handleSwMessage`): shows **no string at all** — silent token clear + `goto('/auth/login')`. No "Session expired" toast exists. The login page itself is the only feedback (flagged — missing user-facing notification).
  - SW `postMessage` payload `{ type: 'AUTH_EXPIRED' }` is not user-visible (machine token).

---
_Doc-vs-code audit: 2026-05-15 — per-flow degradation table added; Token refresh migrated; i18n row added._
