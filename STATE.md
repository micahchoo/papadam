# papadam — State Dashboard

_Ephemeral metrics snapshot. Updated after every session. For accumulated knowledge (decisions, patterns, conventions), run `mulch prime`._

## Current Metrics

| Check | Result |
|-------|--------|
| `svelte-check` | **0 errors, 0 warnings** |
| `eslint` | **0 errors**; some warnings |
| `vitest run` | **715/715 tests** |
| `pytest` | **1260/1260 on Postgres** (`api/test-postgres.sh`), about 50 s, no Redis needed. Coverage last measured 77%, below the 80% gate |
| `ruff` | **clean** |
| `mypy` | **0 errors** (tests included). A new error is a fault, not a baseline |
| `lint-imports` | **11 kept, 0 broken**. Tests and type-only imports do not count |
| `npm run build` | **passes** |

## Known Debt

<!-- Only permanent constraints that affect every session. Not session history. -->

- `transcribe_media` worker not covered by pytest (separate process, no test setup)
- `data-voice` attribute set but unconsumed (Phase 5)
- Annotations route uses placeholder group ID in media links (backend doesn't return group ID on annotations)

## Last Session

_Overwrite this section each session with: what changed, what was completed, any new gaps._

2026-12-27, late: all 22 ideas of the second list are built, inside a new and smaller menu (`docs/architecture/places.md`). See the section "Second list" in `HANDOFF.md`. Gaps: things and to-dos travel in an export, on a stick and in plain folders, but not in the hourly exchange between archives; lists are in no export; Telegram and WhatsApp were tested against a stand-in only; no second archive ran on a real server.
