# papadam — State Dashboard

_Ephemeral metrics snapshot. Updated after every session. For accumulated knowledge (decisions, patterns, conventions), run `mulch prime`._

## Current Metrics

| Check | Result |
|-------|--------|
| `svelte-check` | **0 errors, 0 warnings** |
| `eslint` | **0 errors**; some warnings |
| `vitest run` | **896/896 tests** |
| `pytest` | **1773 passed, 7 skipped** (SQLite), about 30 to 60 s. `test_production_settings` needs a host named `redis`: it fails in a separate worktree and passes in CI. On Postgres: `api/test-postgres.sh`. Coverage last measured 77%, below the 80% gate |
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

2026-12-28: thirteen rounds of looking for cost and waiting; pull requests #2 to #108. Over the same 52 addresses with the same made-up archive: 4,938 to 153 trips to the database, 2,412 to 781 kB. The last two rounds found no more trips to save. They did find faults in backup, exchange, uploads and login, which are cured. Numbers, what was refuted and what is open: section "Cost and waiting" in `HANDOFF.md`.
