# 12 — Stats (instance & group)

**Status:** API only — not surfaced in any user-facing route today.

> This doc is an **admin/observability API reference**, not a user-workflow doc. It lives in the workflows directory for visibility but does not describe a user flow.

Aggregate counts of users / groups / media / annotations at instance and group scope. Admin/observability surface; the endpoints are routed and reachable via admin tooling (curl, scripts, future dashboard).

## Frontend

| Surface | File | Role |
|---|---|---|
| (none) | — | Verified 2026-05-15: zero matches across `ui/src/` for any of the seven endpoint slugs or their PascalCase view names. Planned for an admin dashboard (`papadam-856b` observability seed). |

## Backend

| Endpoint | View | Returns |
|---|---|---|
| `GET /api/v1/instancegroupstats/` | `papadapi.common.views.InstanceGroupStats.list` | All groups + their counts |
| `GET /api/v1/instanceuserstats/` | `papadapi.users.views.InstanceUserStats.list` | All users + their counts |
| `GET /api/v1/instancemediastats/` | `papadapi.archive.views.InstanceMediaStats.list` | All media + per-row stats |
| `GET /api/v1/instanceannotationstats/` | `papadapi.annotate.views.InstanceAnnotationStats.list` | All annotations + stats |
| `GET /api/v1/groupannotationstats/<id>/` | `papadapi.annotate.views.GroupAnnotationStats.retrieve` | Per-group annotation breakdown |
| `GET /api/v1/groupmediastats/<id>/` | `papadapi.archive.views.GroupMediaStats.retrieve` | Per-group media breakdown |
| `GET /api/v1/grouptaggraph/<id>/` | `GroupTagGraphView.retrieve` | Tag distribution for a group |

All use `CustomPageNumberPagination` (default 25) — large instances need `?page_size=` increases.

## Flow

| Admin tool action | Endpoint |
|---|---|
| `curl /api/v1/instancegroupstats/?page=1` | `GET /api/v1/instancegroupstats/` |
| pagination loop | `?page=N` |

- **i18n:** N/A — no user-visible strings; this is an API-only surface.

## Gotchas

- **No frontend consumer** — endpoints are live but unused by the SvelteKit app. Likely a graduation candidate to a `/admin` route or a Grafana scrape target (`papadam-856b`).
- **No caching / aggregation table** — every request runs `COUNT(*)` against the full table. Fine for current sizes; will degrade past ~100k media. Watch for N+1 in serializer if the tags annotation triggers per-row queries.
- **No Prometheus metrics exporter** today — `papadam-856b` (low priority seed) tracks the gap.
- **Permission gating** lives in viewset `permission_classes`; verify before exposing on a public dashboard.
- **`GroupTagGraphView` doubles as a viz endpoint** — not strictly a "stat" but shares the aggregation pattern; see also tagging doc.

---
_Doc-vs-code audit: 2026-05-15 — relabeled as API-only reference; Flow migrated; i18n row marked N/A._
