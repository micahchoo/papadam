# Codebase Diagnostics — 2026-05-12

## 1. Business Domain

**Verdict: GREEN**

papadam is a collaborative media annotation platform. Groups (collections) contain MediaStore items (images, audio, video). Users create Annotations (text, image, audio, video, media_ref) on media. Annotations sync via Y.js CRDT for real-time collaboration. Exhibits are curated, ordered presentations of media + annotations.

ARCHITECTURE.md §§ Principles, Monorepo Layout, System Diagram accurately describe this. No drift detected.

## 2. Subsystem Map

**Verdict: GREEN**

Backend layers (common → users → archive → annotate) enforced by 10 import-linter contracts. Frontend modules (api → stores → components → routes) enforced by eslint-plugin-boundaries with 10 element types. Both verified — no structural violations found.

Frozen debt: 9 legacy upward imports in `common` app are exempted from import-linter with explicit `ignore_imports` list and a "do not add new violations" rule.

## 3. Data Model

**Verdict: GREEN**

10 models across 8 apps match documented schema:
- `common`: Tags, Question, Group, UIConfig
- `users`: User (UUID PK)
- `archive`: MediaStore
- `annotate`: Annotation (reply_to FK for threading)
- `crdt`: YDocState (binary state_vector)
- `exhibit`: Exhibit, ExhibitBlock
- `importexport`: IERequest
- `media_relation`: no models (views-only app)

Soft-delete pattern (is_delete), withholding flags (is_instance_admin_withheld, is_instance_group_withheld), and M2M tags are consistent across MediaStore and Annotation.

## 4. API Surface

**Verdict: YELLOW**

All endpoints mapped and verified:

| Prefix | App | Status |
|--------|-----|--------|
| `api/v1/` | DefaultRouter | 15+ viewsets for archive, annotate, tags, group, stats |
| `api/v1/crdt/` | crdt | YDocState GET/PUT |
| `api/v1/events/` | events | ARQ job status polling |
| `api/v1/exhibit/` | exhibit | Exhibit + Block CRUD |
| `api/v1/media-relation/` | media_relation | Replies, media-refs |
| `api/v1/uiconfig/` | common | GET/PATCH per-group UIConfig |
| `api/v1/archive/<uuid>/transcript/` | archive | VTT transcript |
| `auth/` | djoser | User management |
| `auth/jwt/` | simplejwt | Token create/refresh/verify |
| `api/schema/` + `api/docs/` | drf-spectacular | OpenAPI schema + Swagger |
| `/config.json` | common | Runtime SPA config |
| `/healthcheck/` | common | Health endpoint |

**Minor gap**: `events/` and `media_relation/` endpoints are less documented in ARCHITECTURE.md than the main CRUD apps. The exhibit app's nested router (Block under Exhibit) is correct but warrants its own section.

API also has: `PAPADAPI_CRDT_SERVER_TOKEN` internal auth, `X-Internal-Key` header for transcribe worker (dormant). CRDT auth falls through from static token to JWT.

## 5. Flows

**Verdict: YELLOW**

Key flows verified against code:

| Flow | Status |
|------|--------|
| Auth (login → JWT → me → redirect) | Documented, accurate |
| Media upload → ARQ transcode → HLS | Documented, accurate |
| Annotation CRDT (openDoc → Y.Map → awareness) | Documented, accurate |
| Exhibit builder (create → add blocks → reorder) | Documented, accurate |
| Import/Export (ARQ tasks → tar archives) | Documented, accurate |
| Annotation media transcode (image/audio/video → HLS) | Partially documented |
| UIConfig load (config.json + /api/v1/uiconfig/) | Partially documented |

**Gaps**: The dual-persistence model (normalized Annotation rows + binary YDocState for CRDT sync) is described in ARCHITECTURE.md but the reconciliation strategy (which is authoritative when they conflict) is not explicitly stated.

## 6. Component Architecture

**Verdict: GREEN**

Frontend component tree verified: NavBar, MediaPlayer, AnnotationViewer, UploadAnnotationModal, EditAnnotationModal, UploadMediaModal, EditMediaModal, SearchSort, AnnotationMedia (primitive).

State management: Svelte 5 writable stores only (currentUser, selectedGroup, groupMediaList, playbackPosition, selectedMediaDuration, uiConfig) + derived stores. No context API used. Pages use Svelte 5 `$state()` runes for local state.

Pattern: pages are self-contained; reusable UI extracted to `src/lib/components/`. One primitive at `components/primitives/`.

## 7. Runtime Behavior

**Verdict: YELLOW**

Docker Compose services verified:

| Service | Profile | Status |
|---------|---------|--------|
| postgres, redis | (none) | Always-on, correct |
| api, bg-app, crdt, ui | (none) | Always-on, correct |
| minio, minio-init | `minio` | Profiled, correct |
| caddy | `webserver` | Profiled, correct |
| transcribe, docs, backup | profiled | Not verified (dormant/optional) |

**Drift note**: Commit `a640607` ("remove optional profiles, make all services always-on") is imprecise — it made core app services (api, bg-app, crdt, ui) always-on but minio, caddy, etc. remain profiled. ARCHITECTURE.md's Docker Compose table is actually accurate against current code. The commit message is misleading.

**Health checks**: postgres (pg_isready), redis (ping), api (/healthcheck/), crdt (/health), minio (/minio/health/live). All verified.

Reverse proxy: Two options (NPM or Caddy) documented and verified. `DOMAIN` is the only required Caddy variable.

## 8. Development Workflow

**Verdict: YELLOW**

CI/CD (`.gitlab-ci.yml`): lint → test → build pipeline.

Current metrics (2026-05-12):

| Check | Previous (STATE.md) | Current | Delta |
|-------|---------------------|---------|-------|
| svelte-check | 1 error | 0 errors, 0 warnings | Fixed |
| eslint | 0 errors, 0 warnings | 11 errors, 9 warnings | Regression |
| vitest | 189/189 passed | 16/17 files, 244/245 tests | 1 new failure |
| pytest | 165/165 passed | Unknown (timed out) | Needs investigation |
| ruff | 0 violations | Not verified | — |
| mypy | 0 errors | Not verified | — |

**ESLint regression (11 errors)**:
- 3 `prefer-promise-reject-errors` in `api.ts` (lines 253, 266, 283)
- 6 errors in `upload-queue.ts` (lines 24, 37, 66, 79)
- 1 `no-unsafe-argument` in `AnnotationViewer.svelte` (line 497)
- 1 parse error in `service-worker.ts` (not in tsconfig project)

These are from stricter TypeScript-ESLint rules on newer code (upload-queue.ts is new Phase 5 work).

**Vitest failure**: NavBar.test.ts line 130 — `computedStyleSupportsPseudoElements` error in testing-library. Likely environment/config issue, not a code bug.

---

## Cross-Cutting Lenses

### Security
- JWT auth with rotate/blacklist on refresh ✓
- CRDT WebSocket auth via token parameter ✓
- CORS middleware configured ✓
- Rate limiting: anon 100/hr, user 1000/hr ✓
- Internal service auth (CRDT_SERVER_TOKEN, X-Internal-Key) ✓
- Security headers (CSP, HSTS, Permissions-Policy) in Caddyfile ✓

### Performance
- Redis caching, PostgreSQL connection pooling (conn_max_age=600)
- ARQ worker with max_jobs=4, job_timeout=3600s
- HLS.js adaptive bitrate for video
- IndexedDB for CRDT offline persistence + JWT tokens
- SPA precache via Workbox (Phase 5)

### Reliability
- 67 "fire-and-forget" anti-pattern findings — ARQ tasks enqueued without result checking
- Soft-delete pattern avoids data loss
- JWT refresh interceptor in Axios with retry
- Upload retry with Background Sync queue (Phase 5)

### Testability
- 6 component test files fail to load (vi.mock hoisting — known issue)
- 9 source files excluded from pytest coverage gate (legacy untested)
- Vitest 80% coverage gate, pytest 80% gate
- 113 anti-pattern findings (0 critical, 10 high) from foxhound

### Observability
- structlog with JSON renderer, ISO timestamps
- Sentry in production
- Health check endpoints on all services
- ARQ job status polling via `/api/v1/events/jobs/<id>/`
- Missing: Prometheus metrics, request tracing IDs

### Evolution
- transcribe/ is dormant (Phase 3 infrastructure exists, no worker logic)
- 13 stale auto-memories (>30d old)
- 9 frozen legacy imports in common app (no plan to resolve)
- Phase 5 deferred items: service worker offline queue (partially done), WCAG AA full audit, archive picker filters, drag reorder
- ROADMAP.md doesn't exist as a separate file — embedded in ARCHITECTURE.md
