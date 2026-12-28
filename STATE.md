# papadam — State Dashboard

_Ephemeral metrics snapshot. Updated after every session. For accumulated knowledge (decisions, patterns, conventions), run `mulch prime`._

## Current Metrics

| Check | Result |
|-------|--------|
| `svelte-check` | **0 errors, 0 warnings** |
| `eslint` | **1 error, 7 warnings** — service-worker.ts is not in the tsconfig |
| `vitest run` | **647/647 tests** |
| `pytest` | **1157/1157 on Postgres** (`api/test-postgres.sh`), about 26 s, no Redis needed. Coverage last measured 77%, below the 80% gate |
| `ruff` | **clean** |
| `mypy` | **0 errors** (tests included). A new error is a fault, not a baseline |
| `lint-imports` | **3 of 10 contracts broken** — tests reach other apps through conftest; seed_demo sits in users |
| `npm run build` | **passes** |

## Known Debt

<!-- Only permanent constraints that affect every session. Not session history. -->

- `transcribe_media` worker not covered by pytest (separate process, no test setup)
- `data-voice` attribute set but unconsumed (Phase 5)
- Annotations route uses placeholder group ID in media links (backend doesn't return group ID on annotations)
- Google Fonts loaded via CSS @import (consider self-hosting for production)

## Last Session

_Overwrite this section each session with: what changed, what was completed, any new gaps._

2026-12-27: see `HANDOFF.md`. Built: cover photos, the shape of the sound, speed, spoken answers in between, labels with codes, photos without their place, links with a preview for WhatsApp, collections as plain folders and tables, everyday screens in Hindi, Kannada and Tamil, spoken consent, backup with proof, health page, one install script, and work without a network (open, keep, outbox, home screen).
