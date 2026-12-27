# 15 — Password reset

Self-serve password recovery for users who forgot their credentials. Two-step flow: request a reset email, then submit a new password via a tokenized link. Djoser endpoints exist server-side; no UI consumes them today.

**Status:** not implemented — design needed. Backend plumbing is mounted but unconsumed; no frontend route, no link on the login page, no email template wiring verified.

## Frontend

| Surface | File | Role |
|---|---|---|
| Route (request) | _(none — not implemented)_ | Would collect email → POST `auth.users.reset_password` |
| Route (confirm) | _(none — not implemented)_ | Would parse `{uid}/{token}` from URL → collect new password → POST `auth.users.reset_password_confirm` |
| Route (change, authed) | _(none — not implemented)_ | Settings-page surface for `auth.users.set_password` while logged in |
| Link on login page | _(missing)_ | `ui/src/routes/auth/login/+page.svelte` has no "Forgot password?" affordance — see `01-authentication.md` |
| API client | _(none)_ | `ui/src/lib/api.ts` `export const auth` exposes `login`, `register`, `me` only — no `resetPassword`, `resetPasswordConfirm`, `setPassword` |
| i18n strings | _(none)_ | No surface → no strings; future copy must route through `ui/messages/en.json` and paraglide `m.*()` |

No `+page.svelte` consumes the reset endpoints today. Grep across `ui/src` for `reset_password` / `forgot` returns zero hits.

## Backend

| Endpoint | View | Notes |
|---|---|---|
| `POST /auth/users/reset_password/` | djoser `UserViewSet.reset_password` | Mounted via `re_path(r"^auth/", include("djoser.urls"))` in `api/papadapi/urls.py:141`. Accepts `{email}`; sends reset email if address resolves. **Unconsumed by UI.** |
| `POST /auth/users/reset_password_confirm/` | djoser `UserViewSet.reset_password_confirm` | Accepts `{uid, token, new_password, re_new_password}`. **Unconsumed by UI.** |
| `POST /auth/users/set_password/` | djoser `UserViewSet.set_password` | Authenticated password change: `{current_password, new_password, re_new_password}`. `LOGOUT_ON_PASSWORD_CHANGE: True` invalidates the session. **Unconsumed by UI.** |
| Djoser config | `api/papadapi/config/common.py:201` | `PASSWORD_RESET_CONFIRM_URL: "password/reset/confirm/{uid}/{token}"` — the relative path the emailed link points to. The corresponding SvelteKit route at `ui/src/routes/password/reset/confirm/[uid]/[token]/+page.svelte` does not exist. |
| Djoser config | `api/papadapi/config/common.py:202` | `PASSWORD_RESET_SHOW_EMAIL_NOT_FOUND: False` — endpoint returns 204 regardless of whether the email exists (user-enumeration mitigation). |

All three endpoints are reachable in production today; a curl against them will succeed end-to-end as long as email delivery is configured (see Gotchas).

## Flow

Described as the *expected* flow once UI is built. The "user sees today" column reflects current state.

| User sees / does | Wire / server |
|---|---|
| **(today)** Lands on `/auth/login`, sees Sign In form, **no "Forgot password?" link**. No path forward without contacting an admin. | n/a — UI surface absent. |
| **(expected step 1)** Clicks "Forgot password?" on `/auth/login` → routed to `/auth/password-reset` (or similar) → enters email → submits. | UI POSTs `{ email }` to `/auth/users/reset_password/`. Djoser returns 204 unconditionally. |
| **(expected step 1, server)** _no user-visible state_ | Djoser looks up user by email; if found, mints `{uid, token}` via `default_token_generator`, renders email template with link `${FRONTEND_URL}/password/reset/confirm/{uid}/{token}`, sends via `EMAIL_BACKEND`. |
| **(expected step 2)** Opens email, clicks link → SvelteKit route `/password/reset/confirm/[uid]/[token]` loads → form for new password + confirm. | Route reads `[uid]` and `[token]` from `$page.params`. No prefetch needed — token is validated on submit. |
| **(expected step 2, submit)** Types new password twice, clicks "Reset password" → success toast → redirected to `/auth/login`. | UI POSTs `{ uid, token, new_password, re_new_password }` to `/auth/users/reset_password_confirm/`. 204 = success; 400 = invalid/expired token or password validation failure. UI surfaces the error and stays on page. |
| **(expected, authed change)** From a settings page, types current + new password → submits. | UI POSTs `{ current_password, new_password, re_new_password }` to `/auth/users/set_password/`. Server returns 204 and (per `LOGOUT_ON_PASSWORD_CHANGE: True`) the existing JWTs are no longer trusted on next refresh — UI must clear tokens and redirect to `/auth/login`. |

## Gotchas

- **No email backend wired** if SMTP is unconfigured. `api/papadapi/config/common.py:85-92` falls back to the console backend when `EMAIL_HOST` is unset:

  ```python
  EMAIL_HOST = env.str("EMAIL_HOST", None)
  if not EMAIL_HOST:
      EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"
  else:
      EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
      EMAIL_PORT = env.str("EMAIL_PORT")
      EMAIL_HOST_USER = env.str("EMAIL_HOST_USER", "")
      EMAIL_HOST_PASSWORD = env.str("EMAIL_HOST_PASSWORD", "")
  ```

  In dev or any environment without `EMAIL_HOST`, reset emails are printed to stdout, not delivered. Reset-password is unusable until SMTP env vars are set. Also: no `DEFAULT_FROM_EMAIL` is configured — djoser will use Django's default (`webmaster@localhost`) which most SMTP relays will reject.
- **No "forgot password" link on `/auth/login`** — see `01-authentication.md`. Even if the backend worked, users have no entry point. The login page (`ui/src/routes/auth/login/+page.svelte`) needs a link before this workflow ships.
- **`PASSWORD_RESET_CONFIRM_URL` already points at a non-existent SvelteKit route.** Setting in `config/common.py:204` is `password/reset/confirm/{uid}/{token}`. The corresponding `ui/src/routes/password/reset/confirm/[uid]/[token]/+page.svelte` must be created with exactly that path, or djoser will email a broken link.
- **`PASSWORD_RESET_SHOW_EMAIL_NOT_FOUND: False`** — server returns 204 even for unknown emails. UI must therefore show a generic "If that address is registered, you'll receive an email" message; never reveal email existence.
- **`LOGOUT_ON_PASSWORD_CHANGE: True`** — after `set_password/` succeeds, the existing access/refresh tokens are stale. UI must `clearTokensFromIdb()` (see `ui/src/lib/api.ts`) and route to `/auth/login`. Failing to do so leaves the user with a working-looking session that 401s on the next request.
- **Token TTL** — djoser uses Django's `default_token_generator` (1 day default via `PASSWORD_RESET_TIMEOUT`). Not overridden here. UI must distinguish "token expired" from "token invalid" in the 400 response and offer a re-request link.
- **i18n:** N/A — no UI surface yet. Future strings (form labels, success/error toasts, email-sent confirmation copy) should route through `ui/messages/en.json` via paraglide `m.*()`, unlike the existing `01-authentication.md` strings which are hardcoded English.
- **Custom User PK is UUID** — `{uid}` in the reset URL will be a base64-encoded UUID, not an int. Standard djoser handles this, but any custom serializer or URL pattern must not assume `int`.

---
_Doc-vs-code audit: 2026-05-15 — new stub; password reset not implemented in UI; djoser endpoints mounted but unconsumed._
