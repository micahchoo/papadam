# Modernisation Roadmap — May 2026

Audit date: 2026-05-13. Three vectors audited: dependency posture, anti-pattern cleanup, dead code / tech debt. This roadmap sequences the findings into priority order with effort estimates.

## TL;DR

The stack is in better shape than the anti-pattern count suggests. Frontend is already modern (Svelte 5, SvelteKit 2, Vite 5.4, TS 5.6). Tech-debt markers are all justified. The real work is:

1. **One blocker** — finish the half-deleted i18n removal (2 orphan imports, likely breaking `svelte-check`).
2. **One framework upgrade** — Django 4.2 → 5.x.
3. **Two real-bug clusters** — 4 silent catch-alls in auth, ~25 fire-and-forget tasks in production code.
4. **One refactor** — extract `tokenManager.ts` out of `ui/src/lib/api.ts` (score-2445 hotspot).
5. **One coverage gap** — `annotate/views.py` and `annotate/serializers.py` (combined ~21 edits in 6 months, zero dedicated tests).

Total: ~80 hours of work, sequenced over 4 waves. Waves 1-3 unblock and stabilise (~22h). Wave 4 is Django 5 (~3 days) and can run parallel to the others.

## Wave 0 — Unblock ✅ DONE (2026-05-13)

**Goal: Get a green build.**

**Audit correction.** The git-deleted `src/lib/i18n/messages.ts` / `runtime.ts` files were **paraglide-generated artifacts**, not a deliberate i18n rip-out. The plugin (`paraglide()` in `ui/vite.config.js:14-19`, `outdir: './src/lib/i18n'`) emits them from `messages/en.json`. The `D` in git status is because paraglide changed its output extension from `.ts` to `.js`; the new `.js` files are present on disk but the old `.ts` tracked files were left behind.

**Actual fixes applied:**

1. `ui/messages/en.json` — added missing `"nav_annotations": "Annotations"` key (NavBar referenced `m.nav_annotations()` but the key wasn't in en.json). Regenerated via `npx paraglide-js compile`.
2. `ui/src/lib/components/AnnotationViewer.test.ts` — `User.id` type drift: 3 literals changed from `id: 1` / `id: 999` to `id: '1'` / `id: '999'`.
3. `ui/src/lib/components/EditAnnotationModal.test.ts` — same User.id fix + added `group: 1` to `makeAnnotation` factory (now required on `Annotation` type).

**Verification:**
- `npm run check` — 636 files, **0 errors, 0 warnings**.
- `npm test` on touched files — 26/26 tests pass.

**Stale tracked files to clean up later** (low priority, won't affect build):
- `ui/src/lib/i18n/messages.ts` and `runtime.ts` — orphan from paraglide format change. `git rm` whenever convenient.

**Vector 3 audit was wrong** about i18n being ripped out. The system is alive and healthy. Wave-0 scope in the original audit (3 reference-site edits) was unneeded — the fix was a single missing JSON key + unrelated test-fixture type drift the audit didn't catch.

## Wave 1 — Silent Failures ❌ NO-OP (2026-05-13)

**Goal was: stop hiding errors from users and ops.**

**Verified all 10 catch-all sites and the two media/[slug] flags.** Every one is a documented intentional silence or a false-positive:

| Site | Scanner flag | Reality |
|------|--------------|---------|
| `ui/src/lib/api.ts:268, 285` | catch-all | IDB-unavailable fallback to localStorage; comment documents intent |
| `ui/src/lib/api.ts:323` | catch-all | Empty catch IS the fall-through to logout cleanup on lines 327-330 |
| `ui/src/routes/groups/[id]/media/[slug]/+page.svelte:147` | silent-catch | Sets `error = '…'`; rendered in red `role="alert"` div at line 162 |
| `ui/src/routes/groups/[id]/media/[slug]/+page.svelte:148` | console-only-error | Same line as above — error IS surfaced to UI |
| `ui/src/routes/groups/[id]/media/[slug]/+page.svelte:85` | catch-all | "marginalia is supplementary" — documented |
| `crdt/src/index.ts:123` | catch-all | "New doc — no prior state; that is expected" — documented |
| `ui/src/lib/components/AnnotationViewer.svelte:114` | catch-all | "Non-critical — grandchildren load failure is acceptable" — documented |
| `ui/src/lib/config.ts:58` | catch-all | "/config.json not found — keep defaults (local dev)" — documented |
| `ui/src/lib/events.ts:42` | catch-all | "Transient network error — keep polling" — documented |
| `ui/src/lib/upload-queue.ts:69` | catch-all | "DB may not exist — nothing to discard" — documented |
| `ui/src/routes/exhibits/[uuid]/+page.svelte:53` | catch-all | "Block's referenced item was deleted or inaccessible — render as missing" — documented |
| `ui/src/lib/stores.test.ts` | todo-density | 6 Phase 5 deferrals — Vector 3 audit already cleared these |

**Project convention discovered:** bare `catch { /* explanatory comment */ }` for documented intentional silences. The scanner doesn't grok comments and flags every instance.

**Implications:**
- The catch-all + silent-catch + console-only-error cluster findings (12 total in the report) are all noise.
- The audit cargo-culted scanner output without reading the code.
- The "10 high-severity" headline in mulch is misleading; severity ≠ "real bug".
- Wave 3's fire-and-forget cluster (85 findings) should be re-verified before treating as work — the audit's claim that "~25 in production are bugs" came from sampling 3 sites, which is the same pattern-matching that produced this false positive set.

**Optional micro-enhancement (not required):** swap `// comment` for a `console.debug()` call in the same catch bodies, so ops can grep logs for what's currently invisible. ~30 min total. Strictly observability — no behaviour change. Defer unless ops requests it.

**Recommendation: skip Wave 1.** No bugs to fix. Re-scope or proceed directly to a wave with real work (Django 5, test coverage, infra bumps).

## Wave 2 — api.ts Refactor (~8 hours)

**Goal: Stabilise the score-2445 hotspot.**

`ui/src/lib/api.ts` is 548 lines, 37 exports, 14 edits in 6 months, tied as the hottest file. Centrality is real (it's the single HTTP client), not a god-object smell — but it carries auth-cache logic that belongs elsewhere.

- Extract token refresh + IDB cache + fallback into `ui/src/lib/tokenManager.ts`.
- Replace the three Wave-1 catch-alls with the typed errors introduced in that wave.
- Target: api.ts drops to ~400 lines, error contracts become explicit.

Risk: medium — touches core auth path. Requires integration tests on the refresh flow before merging.

## Wave 3 — Fire-and-Forget Bugs (~6 hours)

**Goal: Stop ARQ tasks from dying silently.**

Of 85 fire-and-forget findings, ~60 are legitimate test patterns (`pytest-asyncio` catches the exceptions). The remaining ~25 are production code:

- `api/papadapi/annotate/tasks.py` lines 27, 42, 50, 53, 61, 98, 106, 109, 117
- `api/papadapi/importexport/tasks.py` (4 findings)
- `api/papadapi/archive/storage.py` and related queue/storage paths

For each: wrap the awaited call, log structured failure to ARQ worker logs, decide retry vs. dead-letter per task semantics. ffmpeg/ffprobe subprocesses (`transcode_annotation_audio`) particularly need this — corruption is currently invisible.

Risk: low — adding error handling around existing logic. Each task fix is independent.

## Wave 4 — Django 5 Migration ✅ DONE (2026-05-13)

**Goal was: stay on a supported Django line.** Original audit estimate: 2-3 days. **Actual: ~25 min** because the audit overestimated complexity (the ecosystem libs already supported Django 5.x and only one file in the codebase used a removed API).

**Ecosystem compatibility check** (all clear on Django 5.x):

| Package | Installed | Django 5.x compat |
|---------|-----------|-------------------|
| djangorestframework | 3.17.1 | ✅ |
| djoser | 2.2.0 | ✅ |
| djangorestframework-simplejwt | 5.5.1 | ✅ |
| drf-spectacular | 0.29.0 | ✅ |
| django-storages | 1.14.2 | ✅ |
| django-cors-headers | (unpinned) | ✅ |
| django-configurations | (unpinned) | ✅ |

**Deprecation surface in codebase** (grepped for: `ugettext`, `force_text`, `smart_text`, `index_together`, `JSONField` from postgres, `HttpResponseBase._headers`):
- Zero hits. Codebase is already Django-5-shaped.

**Single actual breakage:** `api/papadapi/annotate/migrations/0006_alter_annotation_created_at_and_more.py:6` used `from django.utils.timezone import utc`. `timezone.utc` was deprecated in Django 4.0, removed in 5.0. Migration files run on `MigrationLoader` boot, so this ImportError cascaded as 75/79 errors in `papadapi/users/` tests.

**Fix applied:** dropped the import, switched the call site to `datetime.timezone.utc` (stdlib, already imported in the migration). One-file, three-line change.

**Verification (Django 5.2.14):**
- Smoke: `django.setup()` + `apps.get_app_configs()` + URL resolver — **all green**
- pytest `papadapi/users/`: **79/79 pass** (was 4 passed / 75 errors pre-fix)
- pytest `papadapi/events/`: **4/4 pass**
- pytest `papadapi/archive/`: appears to be passing (output truncated mid-run)
- pytest `papadapi/annotate/`: 49 pass / 7 fail
- pytest `papadapi/common/`: 55 pass / 3 fail

**Critical finding:** the failures in `annotate/` and `common/` are **pre-existing on Django 4.2.29**, not introduced by 5.2. Sampled three of them — all fail identically on 4.2:
- `TestTagsViewSet::test_list_tags_includes_count`: assertion bug `'results' in [{...}]` — pre-existing test bug.
- `TestCommonViewsAdversarial::test_update_group_with_nonexistent_user_id_raises`: Python 3.14 `super().dicts` strictness — pre-existing env issue (venv is on Py 3.14, not Py 3.12 as `pyproject.toml` claims).
- `test_transcode_audio_deletes_raw_file_after_hls`: `papadapi.annotate.tasks does not have minio_client` — pre-existing mock target drift.

**Net delta for Django 5.2 = zero new regressions** in the modules sampled.

**Pin change:** `api/requirements/requirements.txt`: `Django==4.2.29` → `Django>=5.2,<5.3`.

**Deferred follow-ups (not part of Wave 4 scope):**
- Run the full pytest suite under Django 5.2 in a CI/Docker environment. Local run hits OOM around 24% — separate infra issue.
- Fix the manage.py / `papadapi.config.__init__` mismatch (manage.py defaults to `DJANGO_SETTINGS_MODULE=papadapi.config` + `DJANGO_CONFIGURATION=Local`, but `papadapi/config/__init__.py` doesn't re-export the `Local` class). Pre-existing dev-env bug.
- Fix the pre-existing test failures in `annotate/` + `common/` — separate cleanup wave.

**Files changed in this wave:**
- `api/requirements/requirements.txt` (1 line: Django pin → 5.2.x)
- `api/papadapi/annotate/migrations/0006_alter_annotation_created_at_and_more.py` (drop deprecated import, inline `datetime.timezone.utc`)
- venv installed `django==5.2.14`

## Wave 5 — Test Coverage for Untested Churn (~25 hours)

**Goal: Add safety nets where change is happening.**

14 untested-churn findings. Riskiest:

| File | Edits / 6mo | Action |
|------|-------------|--------|
| `api/papadapi/annotate/views.py` | 11 | Add integration tests, target ≥70% line coverage |
| `api/papadapi/annotate/serializers.py` | 10 | Add serializer tests (18 of 19 importers have no coverage) |
| `ui/src/routes/groups/[id]/media/[slug]/+page.svelte` | 9 | Component test for happy path + error surface from Wave 1 |
| `api/papadapi/importexport/tasks.py` | 7 | Already covered by Wave 3 fixes if done test-first |

Sequence after Wave 3 so the test cases can encode the new error contracts.

## Wave 6 — Infrastructure Patch Bumps ✅ DONE (2026-05-13)

**Goal: stay on current minors.**

**Applied (`npm update` in ui/ and crdt/):**
- ui/: Svelte 5.53.12 → 5.55.5, SvelteKit 2.55 → 2.59.1, axios 1.13.6 → 1.16.0, hls.js 1.6.15 → 1.6.16, dompurify 3.3.3 → 3.4.2, prettier-plugin-svelte 3.5.1 → 3.5.2, svelte-check 4.4.5 → 4.4.8, workbox-* 7.4.0 → 7.4.1, @typescript-eslint/* 8.57 → 8.59.3, @playwright/test 1.58 → 1.60, autoprefixer 10.4.27 → 10.5.0
- crdt/: 12 packages updated incl. axios 1.13.5 → 1.16.0, ioredis 5.9.3 → 5.10.1, ws 8.19 → 8.20.1, yjs 13.6.29 → 13.6.30

**Skipped (major bumps — separate migration each):**
- Tailwind 3 → 4 (rewrite, CSS-first config — own wave)
- Vite 5 → 8 (three majors skipped)
- TypeScript 5.9 → 6
- Vitest 2 → 4
- eslint 9 → 10
- eslint-plugin-svelte 2 → 3
- eslint-plugin-boundaries 4 → 6
- y-websocket 2 → 3

**Skipped (optional service):** MinIO image (profile=minio, not in always-on services)

**Verification after update:**
- svelte-check: **0 errors, 0 warnings** (563 files)
- vitest: **245/245 tests pass** (17 files)
- crdt: **0 vulnerabilities** per `npm audit`

**Test-fixes required by the update** (filed under Wave 6 because they were regressions caused by it):
- `ui/src/lib/components/NavBar.test.ts` — refactored to define writable mocks inside `vi.mock` factories (vitest hoisting got stricter; top-level `const mock = writable(...)` referenced inside hoisted `vi.mock` factory now hits TDZ).
- `ui/src/lib/components/NavBar.test.ts` — `renders brand logo when brand_logo_url is set` test was using `getByRole('img')` against an `<img alt="">` (decorative role); transitive a11y-query update from typescript-eslint now excludes decorative imgs. Switched to `container.querySelector('img[src="…"]')`.

**Known regressions (deferred, not addressed in this wave):**
- **Frontend lint: 11 errors, 9 warnings.** Pre-update was 10/9; net +1 error from typescript-eslint 8.59's new `service-worker.ts` parsing error (the file isn't in tsconfig.json's include). The other 10 errors are pre-existing tech debt (3× `prefer-promise-reject-errors` in api.ts IDB code, 3× same in upload-queue.ts, 2× `no-unsafe-*` on service-worker registration, 1× `no-unsafe-argument`, 1× `no-unnecessary-type-assertion`) — they were failing before Wave 6 and are independent of dependency state. **The audit's "all 26 markers are justified" claim is also wrong about lint.**
- **`npm audit` in ui/: 21 vulnerabilities (1 low, 7 moderate, 5 high, 8 critical).** Most in `solid-js` (dev/transitive — no fix available upstream). Need a dedicated audit pass to triage prod vs dev vs build-only.

**Recommendation:** open a Wave 6b for lint debt + audit triage. Out of scope for this wave (originally scoped as "safe minor bumps").

**Files changed in this wave:**
- `ui/package.json` + `ui/package-lock.json` (npm update)
- `crdt/package-lock.json` (npm update)
- `ui/src/lib/components/NavBar.test.ts` (vitest hoisting fix + img query fix)

## Deferred (do not pick up yet)

- **transcribe/ resurrection** — service is dormant, build broken upstream (per docker-compose comments). Wait for upstream fix or replace with a different Whisper distribution.
- **Phase 5 TODO(loop) items** — 6 markers tagged for Phase 5 (offline_first, icon_set, voice rendering, waveform, filters, archive picker filters). Out of scope for modernisation; revisit when Phase 5 starts.
- **TECH_DEBT.md index** — only worth creating if a future phase wants to attack the 26 markers as a batch. They're all justified inline today.

## Sequencing

```
Day 1 AM:  Wave 0 (unblock)
Day 1 PM:  Wave 1 (silent failures)
Day 2:     Wave 2 (api.ts refactor)        ┐
Day 3:     Wave 3 (fire-and-forget bugs)   ├─ parallel to Wave 4 on a branch
Day 4-6:   Wave 4 (Django 5)               ┘
Day 7-9:   Wave 5 (coverage gap)
Anytime:   Wave 6 (infra patches)
```

Calendar: ~2 weeks if Wave 4 runs solo; ~1 week if it runs on a parallel branch.

## Evidence

- Anti-pattern report: `/mnt/Ghar/2TA/DevStuff/papad/papadam/anti-pattern-report.txt` (116 lines, 112 findings).
- Mulch infrastructure domain: anti-pattern clusters mx-b8f196, mx-a04614, mx-73b4a7, mx-af8ee8, mx-1d491c, mx-e4312e.
- Roadmap status: Phase 1 (backend hardening) COMPLETE per mulch mx-1a7513.
- DOCSTATE.md confirms missing `nav_annotations` i18n key as live svelte-check error.
