# papadam — State Dashboard

_Ephemeral metrics snapshot. Updated after every session. For accumulated knowledge (decisions, patterns, conventions), run `mulch prime`._

## Current Metrics

| Check | Result |
|-------|--------|
| `svelte-check` | **0 errors, 0 warnings** — `nav_annotations` i18n key fixed |
| `eslint` | **11 errors, 9 warnings** — regression from new Phase 5 code (upload-queue.ts, api.ts, service-worker.ts) |
| `vitest run` | **16/17 files, 244/245 tests** — NavBar.test.ts:130 failure (computedStyleSupportsPseudoElements) |
| `pytest` | **timed out at 120s** — run locally via `make test-api` |
| `ruff` | **unverified** (run locally) |
| `mypy` | **unverified** (run locally) |
| `lint-imports` | **unverified** (run locally) |
| `npm run build` | **unverified** (run locally) |

## Known Debt

<!-- Only permanent constraints that affect every session. Not session history. -->

- `transcribe_media` worker not covered by pytest (separate process, no test setup)
- `data-voice` attribute set but unconsumed (Phase 5)
- 6 component test files fail to load (vi.mock hoisting issue) — tests within them pass if file loads
- Pre-existing `nav_annotations` i18n key missing (NavBar.svelte:34) — needs message catalog entry
- Annotations route uses placeholder group ID in media links (backend doesn't return group ID on annotations)
- Google Fonts loaded via CSS @import (consider self-hosting for production)
- ESLint regression (11 errors): `api.ts` Promise.reject (3), `upload-queue.ts` (6), `AnnotationViewer.svelte` (1), `service-worker.ts` tsconfig (1)
- Vitest regression: NavBar.test.ts:130 fails with `computedStyleSupportsPseudoElements` (testing-library environment)

## Last Session

_Overwrite this section each session with: what changed, what was completed, any new gaps._

Codebase diagnostics run (2026-05-12):
- 8-level analysis produced verdicts: 4 GREEN (business domain, subsystem map, data model, component architecture), 4 YELLOW (API surface, flows, runtime behavior, dev workflow)
- Diagnostics report written to `docs/architecture/diagnostics-2026-05-12.md`
- Fixes since last session: `nav_annotations` i18n key resolved (svelte-check now clean)
- Regressions: eslint 0→20 problems (new Phase 5 code not fully linted), vitest 189/189→244/245 (1 NavBar test failure)
