# 16 — Account management

User-facing management of one's own account: editing profile fields (first/last name, email), changing the email address with verification, and deleting the account. Also covers the email-verification surface that today's djoser config has disabled.

**Status:** not implemented — design needed

The SvelteKit app does not expose any account-management UI. The settings route (`ui/src/routes/settings/+page.svelte`) covers UIConfig (branding, language, fonts, player controls), collections (Groups), and import/export — it has no account section, no profile editor, no email-change form, and no delete-account control. The backend exposes djoser endpoints for these operations but they are unconsumed by the frontend.

## Frontend

| Surface | File | Role |
|---|---|---|
| Route | `ui/src/routes/settings/+page.svelte` | UIConfig + Groups + Import/Export only — **no account section today** |
| Route (proposed) | `ui/src/routes/settings/account/+page.svelte` | Would host profile/email/deletion forms |
| API client | `ui/src/lib/api.ts` `export const auth` | Today exposes only `login`, `register`, `me` — no `updateMe`, `setEmail`, `deleteMe` |
| Store | `ui/src/lib/stores.ts` `currentUser` | Already hydrated by `auth.me()` on layout mount; would need re-hydration after a profile/email update |

## Backend

| Endpoint | View | Notes |
|---|---|---|
| `PATCH /auth/users/me/` | djoser `UserViewSet.me` | Updates fields permitted by `UserMEApiSerializer` (`papadapi.users.serializers`) — confirm which fields are writable before wiring UI |
| `POST /auth/users/set_email/` | djoser | Requires `current_password` + `new_email`; with `SEND_ACTIVATION_EMAIL: False` and `SEND_CONFIRMATION_EMAIL: False` the change is immediate, no verification email |
| `POST /auth/users/reset_email/` | djoser | Forgot-email-style reset; disabled-by-config in current setup |
| `DELETE /auth/users/me/` | djoser | Requires `current_password`; performs Django `User.delete()` — see Gotchas re: CASCADE |
| `POST /auth/users/activation/`, `POST /auth/users/resend_activation/` | djoser | Mounted via `djoser.urls` but inert: `SEND_ACTIVATION_EMAIL: False` in `api/papadapi/config/common.py:208` means no activation token is ever emailed; new users are active immediately |
| Config | `api/papadapi/config/common.py:201–214` `DJOSER` dict | Source of truth for activation/confirmation/email behavior |
| Model | `papadapi.users.models.User` (extends `AbstractUser`, UUID PK; `REQUIRED_FIELDS = ["first_name", "last_name"]`) | Profile-editable fields per Django defaults: `first_name`, `last_name`, `email`. `username` change goes via `set_username`. |

## Flow — edit profile

| User sees / does | Wire / server |
|---|---|
| Navigates to `/settings/account` (route does not exist today) — **no UI today** | — |
| Sees pre-filled `first_name`, `last_name`, `email` fields seeded from `$currentUser` — **no UI today** | — |
| Edits fields, clicks "Save profile" — **no UI today** | `auth.updateMe({ first_name, last_name })` → `PATCH /auth/users/me/` (djoser `UserViewSet.me`) — **client function does not exist** |
| On success: store re-hydrates from response, "Saved" indicator shows — **no UI today** | `currentUser.set(data)` |
| On validation failure: per-field errors displayed — **no UI today** | djoser returns `{ field: [messages] }` |
| On network down: banner "Unable to reach the server." — **no UI today** | — |

## Flow — change email

| User sees / does | Wire / server |
|---|---|
| In the account section, clicks "Change email" — **no UI today** | — |
| Modal asks for `new_email` and `current_password` — **no UI today** | — |
| Submits — **no UI today** | `auth.setEmail({ new_email, current_password })` → `POST /auth/users/set_email/` — **client function does not exist** |
| With current djoser config (`SEND_ACTIVATION_EMAIL: False`, `SEND_CONFIRMATION_EMAIL: False`): change is immediate, no verification email is sent — **no UI today** | djoser writes `email` directly on the user row |
| Store re-hydrated; new email shown — **no UI today** | `auth.me()` → `currentUser.set(data)` |
| On wrong password: error "Invalid password." — **no UI today** | djoser 400 with `current_password` field error |
| On duplicate email: error "Email already in use." — **no UI today** | djoser 400 with `new_email` field error |

## Flow — delete account

| User sees / does | Wire / server |
|---|---|
| In the account section, clicks "Delete account" — **no UI today** | — |
| Sees a destructive-confirm modal explaining what cascades (all annotations, all uploaded media, all exhibits, all collections they own) — **no UI today** | — |
| Types username or "DELETE" to confirm, enters `current_password`, clicks "Permanently delete account" — **no UI today** | — |
| Submits — **no UI today** | `auth.deleteMe({ current_password })` → `DELETE /auth/users/me/` — **client function does not exist** |
| Server hard-deletes the user; FK cascade removes all owned `Annotation`, `MediaStore`, `Group`, and `ImportExport` rows (see Gotchas) — **no UI today** | Django `User.delete()` walks reverse FKs with `on_delete=CASCADE` |
| Client clears tokens, redirects to a goodbye/landing page — **no UI today** | `clearTokensFromIdb()` + `localStorage.removeItem(...)` + `goto('/auth/login')` |
| On wrong password: error "Invalid password." — **no UI today** | djoser 400 |

## Gotchas

- **Settings route hosts only UIConfig + import/export today** — no account section.
- **Account deletion = hard delete with CASCADE.** djoser `DELETE /auth/users/me/` calls Django `User.delete()`. Confirmed FK definitions for owned content all use `on_delete=models.CASCADE` against `users.User`:
  - `api/papadapi/annotate/models.py:116–119` — `Annotation.created_by`
  - `api/papadapi/archive/models.py:88–91` — `MediaStore.created_by`
  - `api/papadapi/common/models.py:45–48` — `Group.created_by` (also `Group.users` M2M membership rows drop)
  - `api/papadapi/importexport/models.py:10` — `IERequest.requested_user`

  Deleting a user therefore destroys every annotation they authored, every media file they uploaded, every collection they created, and every import/export request — across all collections they belonged to, even ones they did not own. The UI must surface this scope explicitly in the confirm modal; without that, deletion is a silent data-loss footgun for any collaborator.
- **Email verification not implemented.** djoser ships activation endpoints (`activation/`, `resend_activation/`, `reset_email/`) but they are gated by `DJOSER` settings in `api/papadapi/config/common.py:201–214`: both `SEND_ACTIVATION_EMAIL: False` (line 208) and `SEND_CONFIRMATION_EMAIL: False` (line 206). No email backend is wired. Until those flip to `True` and an SMTP/transactional-email backend lands, any "verify your new email" UX is a lie — there is no verification round-trip.
- **`username` is not the same surface as `email`.** djoser has a separate `set_username/` endpoint and `USERNAME_RESET_SHOW_EMAIL_NOT_FOUND: False`. If username changes become a product requirement, treat them as a fourth flow — they don't ride along with the profile-edit flow above.
- **`UserMEApiSerializer` is the writable contract**, not the default djoser serializer. `DJOSER.SERIALIZERS.current_user` and `.user` both override to `papadapi.users.serializers.UserMEApiSerializer` (`common.py:210–213`). Before wiring `PATCH /auth/users/me/` in the UI, audit that serializer's `fields` / `read_only_fields` — the editable surface is defined there, not by the User model alone.
- **Token invalidation on account deletion is client-side only.** Issued JWTs remain technically valid until their expiry; the user row being gone means subsequent `/auth/users/me/` calls 401, but in-flight access tokens are not revoked server-side. Acceptable for now (short access-token TTL) but note for the design.
- **`LOGOUT_ON_PASSWORD_CHANGE: True`** is set — relevant if a future "change password" flow joins this surface; the user will be force-logged-out after `set_password/`.
- **i18n:** N/A — no UI surface yet. When built, route all copy through paraglide `m.*()` from `ui/messages/en.json` from day one (the existing auth routes are hardcoded English — do not replicate that debt here).

---
_Doc-vs-code audit: 2026-05-15 — new stub; account management not implemented in UI; djoser endpoints available._
