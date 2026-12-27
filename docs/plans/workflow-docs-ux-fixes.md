# Plan — workflow docs UX-fix pass

**Goal:** raise `docs/architecture/workflows/` from "engineering wire diagrams" to "UX-decision-ready reference" by fixing doc-vs-code drift, surfacing failure/latency/i18n/auth UX states, and filling missing user-visible workflows.

**Source:** UX-engineer review of the 14 workflow docs (2026-05-15). 22 findings across BLOCKING (5) / HIGH (10) / POLISH (7), plus 12 missing workflows. Findings cite `file:section` and were spot-checked against code.

**Sequencing principle:** correctness before coverage before polish. Phase N+1 doesn't start until Phase N's exit criteria are met. Within a phase, waves group parallelizable tasks (no shared file, no cross-doc dependency); waves run serially.

---

## Phase 1 — Truth fixes (BLOCKING) — eliminate doc-vs-code drift

**Goal:** after this phase, designers can trust every existing doc. No claim contradicts code.

**Exit criteria:**
- Every claim flagged by the reviewer as "code reality contradicts doc" is corrected, struck, or quarantined behind a "not surfaced today" callout.
- A "Doc-vs-code audit" line at the top of each touched file records date + commit verifying.

### Wave 1.1 — independent files (parallel — 4 workers)

| Task | File | Action |
|---|---|---|
| T1.1.a | `13-crdt-collaboration.md` | Strip awareness UI claims; replace with "awareness layer is wired in `crdt.ts` but no UI surface consumes peer state today." |
| T1.1.b | `04-media-upload.md` | Rewrite Flow to show real UX: "Converting…" text, no %/ETA, no auto-refresh; static fallback copy `Media is being processed. Refresh the page to check progress.` |
| T1.1.c | `07-annotation-crud.md` | Promote "Edit does not flow to CRDT" from bullet to a dedicated `## Stale view (known)` subsection; specify expected reconciliation UX (none today). |
| T1.1.d | `10-exhibits.md` | Add `## Flow — anon viewer hits a private block`: trace placeholder, quote the visible copy, flag as data-leak vector (caption may quote private metadata). |

### Wave 1.2 — `06-media-playback.md` (serial — single worker, two edits in one pass)

| Task | File | Action |
|---|---|---|
| T1.2.a | `06-media-playback.md` | (i) Cross-link to T1.1.a — note awareness/playhead-broadcast is not surfaced. (ii) Re-classify the transcript-500 case under `## Silent fail` with the "Transcript unavailable" copy + recommended retry affordance. |

**Phase 1 dispatch shape:** 1 wave of 4 parallel + 1 wave of 1. ~5 file edits.

---

## Phase 2 — UX state coverage (HIGH) — failure, latency, i18n, auth

**Goal:** every workflow's user-perceivable failure surfaces, latency cliffs, i18n hooks, and auth-expired behavior are documented.

**Exit criteria:**
- Each touched workflow now has a "Failure & loading states" subsection or equivalent.
- Project-wide i18n contract exists; every doc has an i18n row in Gotchas.
- A new `.claude/rules/` entry forbids merging user-visible English strings that bypass `ui/messages/`.

### Wave 2.1 — independent per-doc additions (parallel — 8 workers)

| Task | File | Action |
|---|---|---|
| T2.1.a | `01-authentication.md` | Add `## Flow — auth expired mid-action`: which actions toast-and-resume vs silent-redirect; whether form state is preserved. Commit on registration auto-login UX (currently deferred). |
| T2.1.b | `04-media-upload.md` | Add Gotcha: queued offline uploads visible only in modal; no banner; no auto-retry-on-reconnect surface. |
| T2.1.c | `08-annotation-replies.md` | Add latency budget — N>5 replies becomes user-perceivable; specify required loading shimmer/skeleton. |
| T2.1.d | `10-exhibits.md` | Add block-render fan-out section: per-block `archive.get`, incremental render, layout shift; specify skeleton requirement. |
| T2.1.e | `11-importexport.md` | Document user-facing state copy: pending → in_progress (no percent) → complete (link)/failed (reason verbatim). Flag raw-error leak. |
| T2.1.f | `13-crdt-collaboration.md` | Add `## Connection state UX` — what user should see on websocket drop/reconnect (today: nothing). |
| T2.1.g | `05-media-browse.md` | Add copy-confirmation UX requirement: orphan-annotation warning in copy modal. |
| T2.1.h | `07-annotation-crud.md` | Add orphan-annotation UX state: filtered from group queries, visible in user's global `/annotations` list — describe dead-end. |

### Wave 2.2 — cross-cutting i18n contract (serial — 1 worker)

| Task | Scope | Action |
|---|---|---|
| T2.2.a | every workflow file | Append `**i18n:**` row to each Gotchas section listing user-visible strings the doc touches and whether they route through `ui/messages/en.json`. |
| T2.2.b | `.claude/rules/i18n-strings.md` | New scoped rule: user-visible English strings in `ui/` must come from paraglide messages; doc PRs must update affected workflow file's i18n row. |

**Phase 2 dispatch shape:** 1 wave of 8 parallel + 1 wave of 1 cross-cutting. ~10 file edits + 1 new rule.

---

## Phase 3 — Polish + missing workflows — completeness

**Goal:** docs are publish-or-audit ready. Two-column Flow format adopted. 9 new workflow stubs cover the missing user-visible flows.

**Exit criteria:**
- README has a cross-flow user-journey map.
- Every Flow section is two-column (user verb / wire call).
- 9 new workflow files exist for previously-undocumented flows, each labelled with implementation status (`live` / `partial` / `not implemented — design needed`).

### Wave 3.1 — independent polish edits (parallel — 7 workers)

| Task | File | Action |
|---|---|---|
| T3.1.a | `README.md` | Add `## User journeys` stitching upload → annotate → reply → exhibit + onboarding journey. |
| T3.1.b | `02-uiconfig.md` | Note admin edits apply only on next layout mount (page reload); no live propagation. |
| T3.1.c | `06-media-playback.md` | Add a11y row: native HLS vs `hls.js` controls; caption-vs-transcript distinction; keyboard map. |
| T3.1.d | `14-offline-service-worker.md` | Add per-flow degradation table: upload (queued), annotation (read-only), playback (cached HLS), exhibit (cached). |
| T3.1.e | `09-annotation-tagging.md` | Document rename-confirmation UX requirement; specify tag-delete behavior (cascade? orphan?). |
| T3.1.f | `03-groups.md` | Add add-user picker UX — `users/search` typeahead resolution, no fuzzy match documented. |
| T3.1.g | `12-stats.md` | Move under "Backend reference" or label "Not user-visible — admin-only endpoint surface." |

### Wave 3.2 — two-column Flow format adoption (serial scaffold + parallel migration)

| Task | Scope | Action |
|---|---|---|
| T3.2.a | `README.md` | Document two-column Flow template (left = user action/state; right = wire call). Single template, all docs follow. |
| T3.2.b | each of 14 existing workflow files | Migrate Flow sections to two-column format. **14 parallel workers**, one per file. Format-only; no semantic change. |

### Wave 3.3 — new workflow stubs (parallel — 9 workers)

Each new file follows the same shape as existing ones plus a top-line `**Status:**` field.

| Task | File | Coverage |
|---|---|---|
| T3.3.a | `15-password-reset.md` | djoser password reset endpoints + missing UI route |
| T3.3.b | `16-account-management.md` | Profile edit, email change, account deletion, email verification |
| T3.3.c | `17-notifications.md` | Reply / share / mention notification surface — currently absent |
| T3.3.d | `18-error-reporting.md` | "Report a bug" / feedback channel — currently absent |
| T3.3.e | `19-annotations-global-list.md` | Existing `/annotations` route — document the cross-group list flow |
| T3.3.f | `20-member-directory.md` | Existing `users/search` endpoint as a user-facing surface |
| T3.3.g | `21-onboarding.md` | `extra_group_response` JSON end-to-end (Question + Group + MediaStore) |
| T3.3.h | `22-admin-soft-delete.md` | Soft-delete recovery / admin restore flow across MediaStore + Annotation |
| T3.3.i | `23-mobile-touch.md` | Annotation creation, exhibit reorder drag-handles on touch; offline mobile flows |

**Phase 3 dispatch shape:** 1 wave of 7 parallel + 1 wave (1 serial scaffold + 14 parallel migrations) + 1 wave of 9 parallel. ~30 file edits/creates.

---

## Sequencing summary

```
Phase 1 (truth)        : Wave 1.1 (4‖) → Wave 1.2 (1)
                          └── exit gate: zero doc-vs-code contradictions
Phase 2 (UX state)     : Wave 2.1 (8‖) → Wave 2.2 (1 serial cross-cutting)
                          └── exit gate: every doc has failure + i18n rows
Phase 3 (polish + new) : Wave 3.1 (7‖) → Wave 3.2 (1 scaffold + 14‖) → Wave 3.3 (9‖)
                          └── exit gate: two-column flows + 9 new stubs
```

Total: ~50 file edits/creates across 3 phases, 5 waves. Per the delegation protocol (CLAUDE.md), every parallel wave shares one prefix containing the existing workflow READMEs + the UX review findings; deltas are per-task action lines.

## Risks

- **Phase 1 missed drift**: if the reviewer overlooked a contradiction, Phase 2 builds on a false foundation. Mitigation: spot-check 3 random code paths after Phase 1 wave 1.2.
- **Two-column Flow migration drift**: T3.2.b is mechanical; risk is workers paraphrasing the user verbs differently. Mitigation: T3.2.a template includes 2 worked examples; reviewer pass after wave.
- **Missing-workflow stubs become aspirational**: T3.3.a-i risk drifting from "documented existing flow" to "designed-not-built future." Mitigation: enforce `Status:` field with one of three literal values.

## Non-goals

- No code changes. Docs only.
- No tests added. Docs only.
- No design decisions resolved (e.g., what auto-login policy should be) — only documents the current state and what design needs to commit to.
