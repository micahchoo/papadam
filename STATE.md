# papadam — State Dashboard

_Ephemeral metrics snapshot. Updated after every session. For accumulated knowledge (decisions, patterns, conventions), run `mulch prime`._

## Current Metrics

| Check | Result |
|-------|--------|
| `svelte-check` | **0 errors, 0 warnings** |
| `eslint` | **12 errors, 9 warnings** — api.ts, upload-queue.ts, service-worker.ts tsconfig, annotations page, paths.ts mock |
| `vitest run` | **247/247 tests** |
| `pytest` | **352/352 on SQLite and on Postgres** (`TEST_DATABASE_URL`), 14–26 s with `-n 4`, no Redis needed. Coverage 70%, below the 80% gate |
| `ruff` | **1 error** (one long line in archive/tests/test_permissions.py) |
| `mypy` | **67 errors in 10 files** (72 before this session) |
| `lint-imports` | **3 of 10 contracts broken** — tests reach other apps through conftest; seed_demo sits in users |
| `npm run build` | **not run after this session's edits** |

## Known Debt

<!-- Only permanent constraints that affect every session. Not session history. -->

- `transcribe_media` worker not covered by pytest (separate process, no test setup)
- `data-voice` attribute set but unconsumed (Phase 5)
- Annotations route uses placeholder group ID in media links (backend doesn't return group ID on annotations)
- Google Fonts loaded via CSS @import (consider self-hosting for production)
- ESLint regression (11 errors): `api.ts` Promise.reject (3), `upload-queue.ts` (6), `AnnotationViewer.svelte` (1), `service-worker.ts` tsconfig (1)

## Last Session

_Overwrite this section each session with: what changed, what was completed, any new gaps._

2026-12-27: see `HANDOFF.md`. Private collections closed at the API, broken tests repaired, `/auth` routing fixed.
Gap: files in storage are still public to anyone who has the link.
