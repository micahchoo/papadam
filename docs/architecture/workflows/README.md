# Workflows — backend/frontend split audit

One file per user-visible workflow. Each file lists:

- **Frontend**: SvelteKit routes, Svelte components, `api.ts` methods, stores.
- **Backend**: URL paths, DRF views/viewsets, models touched, ARQ tasks (if any).
- **Flow**: end-to-end walk-through.
- **Gotchas**: edge cases, contracts, known hazards.

Source of truth at audit time: `api/papadapi/urls.py`, `ui/src/lib/api.ts`, `ui/src/routes/`, `ui/src/lib/components/`.

## Index

| # | Workflow | Entry route | Backend root |
|---|---|---|---|
| 01 | [Authentication](01-authentication.md) | `/auth/login`, `/auth/register`, `/auth/logout` | `/auth/jwt/*`, `/auth/users/*` |
| 02 | [UIConfig (theming)](02-uiconfig.md) | `/+layout.svelte`, `/settings` | `/api/v1/uiconfig/` |
| 03 | [Groups](03-groups.md) | `/groups`, `/groups/[id]`, `/settings` | `/api/v1/group/` |
| 04 | [Media upload](04-media-upload.md) | UploadMediaModal (in group page) | `/api/v1/archive/` |
| 05 | [Media browse & search](05-media-browse.md) | `/groups/[id]` | `/api/v1/archive/?…` |
| 06 | [Media playback](06-media-playback.md) | `/groups/[id]/media/[slug]` | `/api/v1/archive/<uuid>/transcript/` + HLS files |
| 07 | [Annotation CRUD](07-annotation-crud.md) | Media page + UploadAnnotationModal | `/api/v1/annotate/` |
| 08 | [Annotation replies (threaded)](08-annotation-replies.md) | AnnotationViewer | `/api/v1/media-relation/` |
| 09 | [Annotation tagging](09-annotation-tagging.md) | AnnotationViewer / EditAnnotationModal | `/api/v1/annotate/{add,remove}_tag/` |
| 10 | [Exhibits](10-exhibits.md) | `/exhibits`, `/exhibits/[uuid]`, `…/edit` | `/api/v1/exhibit/` |
| 11 | [Import / Export](11-importexport.md) | `/settings` | `/api/v1/import/`, `/api/v1/export/` |
| 12 | [Stats](12-stats.md) | (admin-facing; no dedicated UI route) | `/api/v1/{instance,group}*stats/` |
| 13 | [CRDT collaboration](13-crdt-collaboration.md) | Media page (background) | `crdt/` container + `/api/v1/crdt/<uuid>/` |
| 14 | [Offline & PWA](14-offline-service-worker.md) | service-worker.ts | `/auth/jwt/refresh/` (re-issued by SW) |

## User journeys

Multi-step journeys stitched from the workflows above. Workflow numbers in brackets.

- **Capture → publish:** upload media [04] → wait for transcode [04] → annotate [07] → reply to comment [08] → add to exhibit [10] → share public link [10]
- **Collaborate live:** open media page [06] → CRDT doc opens [13] → another user joins → annotation create/delete mirror live [07, 13] → edit DOES NOT mirror [07: Stale view] → reload to reconcile
- **Onboard a new group member:** admin creates group [03] → adds user [03] → uploads first media [04] → answers extra_group_questions [21]
- **Recover from offline:** offline → upload attempted [04, 14: upload-queue] → online → SW replays → no banner [04: no auto-refresh]
- **Auth expires mid-session:** any action → 401 → SW refresh [01] → either silent retry OR `auth-expired` postMessage → redirect to /auth/login [01]

## Flow format

Every `## Flow — <name>` section in workflow docs uses a two-column markdown table:

| User sees / does | Wire / server |
|---|---|
| navigates to /groups | GET /api/v1/group/ |
| sees "Loading…" spinner | (await) |
| sees paginated list | renderer |

Rules:
- Left column quotes actual user-visible strings ("Uploading…", "Transcript unavailable.") verbatim.
- Right column names HTTP verb + path or side effect.
- Conditional branches get their own table or are noted inline ("if 401 → see 01-authentication").
- "(await)" or "(no wire)" is fine when the user state changes without server interaction.

## Cross-cutting infrastructure

- **Runtime config**: `/config.json` (`RuntimeConfigView`) — served by Django, consumed by `ui/src/lib/config.ts` on layout mount. Provides `API_URL` and `CRDT_URL` so UI bundles ship environment-agnostic.
- **Health**: `/healthcheck/` (`HealthCheck`) — used by docker-compose healthcheck + Caddy/NPM probes.
- **OpenAPI schema**: `/api/schema/` + `/api/schema/swagger-ui/` (drf-spectacular).
- **Admin**: `/nimda/` (Django admin, renamed to avoid common scans).
- **Tags**: `/api/v1/tags/` (`TagsViewSet`) — read-only listing used by SearchSort and EditModals.
- **User search**: `/api/v1/users/search/` (`SearchUserView`) — typeahead for group membership UI.

---
_Doc-vs-code audit: 2026-05-15 — user journeys + Flow template added._
