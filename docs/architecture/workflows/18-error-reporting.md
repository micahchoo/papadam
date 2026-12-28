# 18 — Error reporting & user feedback

**Status:** not implemented — design needed

> No in-app feedback affordance, no error-reporting form, no client-side telemetry. The only user-facing channel today is a `mailto:` link in the footer. Backend Sentry hook exists but is opt-in via env var. This doc captures the gap so the shape of a future implementation can be designed against a known baseline.

## Frontend

- **No "Report a bug" button, modal, or route.** No matches for `feedback` / `report.a.bug` / `bug.report` in `ui/src/`.
- **No client-side error tracker wired.** No `Sentry`, `Rollbar`, `Bugsnag`, or `GlitchTip` import in `ui/src/` or `ui/package.json`. Uncaught errors land in the browser console only.
- **No SvelteKit `+error.svelte` feedback CTA.** Any error page the framework renders has no "tell us what happened" affordance.
- **No global `ErrorBoundary`-style component.** Component-level try/catch handlers swallow errors silently or surface them as inline messages without any "report" action.
- **Only user-facing error channel wired today:** the service worker's `postMessage({ type: 'AUTH_EXPIRED' })` → `+layout.svelte` `handleSwMessage` listener, which clears tokens and redirects to `/auth/login` with no toast or copy (see 01-authentication.md and 14-offline-service-worker.md).
- **Contact affordance:** `ui/src/routes/+layout.svelte:97` — `mailto:wellbeing@aruvu.org` in the footer. This is the only path a user has to report anything; it does not capture browser/session/error context.

## Backend

- **No `feedback` / `report` / `bug` Django app.** `api/papadapi/` apps: `annotate`, `archive`, `auth`, `common`, `config`, `exhibits`, `groups`, `media`, `stats`, `uiconfig`, `users` — none is a feedback-collection surface.
- **No `/api/v1/feedback/`-style endpoint** or serializer. No matches for `feedback` / `bug.?report` under `api/papadapi/`.
- **Sentry backend hook exists but is opt-in.** `api/papadapi/config/production.py:31–67` reads `SENTRY_KEY` from env and, only if set, imports `sentry_sdk` and calls `sentry_sdk.init(dsn=…, environment=SENTRY_ENV)`. `sentry-sdk` is listed in `api/requirements/requirements-prod.txt`. `api/service_config.env.sample:30–32` ships `SENTRY_KEY=` blank. So: if the deployer fills `SENTRY_KEY`, server-side exceptions ship to Sentry; otherwise nothing leaves the server beyond stdout. An event holds the fault and its stack, but no request, breadcrumbs or values of variables, because those can hold signed links. Traces are off; there is no setting for them, only `traces_sample_rate` in that file.
- **No frontend Sentry counterpart.** Server errors get captured (when configured); client errors (which is most of what users actually see) do not.
- **No structured server log shipping** beyond Sentry — Django default logging to stdout, captured by whatever runs the container.

## Flow — report a bug

| User sees / does | Wire / server |
|---|---|
| User hits an error (broken upload, blank page, stale data, failed annotation save) | error logged to browser console; in some cases an inline component message renders; in many cases the failure is silent |
| User looks for a way to report it — finds nothing in the UI | no `report-bug` route, no feedback modal, no error-page CTA |
| User scrolls to footer, sees `Email: wellbeing@aruvu.org` | `mailto:wellbeing@aruvu.org` link in `+layout.svelte:97` |
| User opens their mail client, writes free-form description from memory | no browser/session/URL/build-hash/error-stack auto-attached |
| Maintainer receives email with no machine context, tries to reproduce | no correlated server-side trace unless `SENTRY_KEY` was configured AND the failure was server-side AND it happened in the same window |
| Maintainer responds (or doesn't) via email | no ticket ID, no status visible to the user, no follow-up surface inside the app |

Nothing — user must find a contact channel externally. The flow lives entirely outside the product.

## Gotchas

- **No error tracker wired today** on the frontend; backend Sentry is opt-in and only fires if `SENTRY_KEY` env is set in production config. Failures land in browser console + server stdout only.
- **Auth-expired postMessage is the only user-facing error channel** wired via SW today (see 01-authentication.md) — and it shows no copy at all, just a silent redirect to `/auth/login`. Even this "channel" doesn't tell the user what happened.
- **No structured feedback form** — even an open-text or "something went wrong" modal is absent. Nothing captures build SHA, route, user ID, recent actions, or error stack at the moment of failure.
- **`mailto:` is a dead drop, not a channel** — no ticket ID returned, no status, no de-duplication, no triage queue. Maintainers cannot tell whether two emails describe the same bug.
- **Sentry DSN is partially hard-coded** (`production.py:64`: `"https://" + SENTRY_KEY + ".ingest.de.sentry.io/4507826585862224"`) — the project ID is baked in, only the key is env-driven. Rotating to a different Sentry project requires a code change.
- **No release / build SHA wired into either Sentry init or any feedback surface** — server-side issues that do get captured have no source-map / release tagging.
- **i18n:** N/A — no UI surface yet.

---
_Doc-vs-code audit: 2026-05-15 — new stub; error reporting / feedback channel absent from the stack.
