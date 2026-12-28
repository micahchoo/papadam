# 02 — UIConfig (theming & profile)

Per-group customization served from the backend as JSON, applied to the page as CSS variables and a `data-profile` attribute on `<html>`. This is what makes the UI a "rendering engine" rather than a hardcoded skin.

## Frontend

| Surface | File | Role |
|---|---|---|
| Layout | `ui/src/routes/+layout.svelte` | On mount: `Promise.all([auth.me(), loadUIConfig()])` |
| Loader | `ui/src/lib/config.ts` `loadUIConfig` | Calls `uiconfig.get()`, sets CSS vars on `:root`, sets `document.documentElement.dataset.profile` |
| API client | `ui/src/lib/api.ts` `uiconfig.get`, `uiconfig.patch` | `GET` and `PATCH /api/v1/uiconfig/` |
| Store | `ui/src/lib/stores.ts` `uiConfig` | Reactive copy of current config |
| Settings route | `ui/src/routes/settings/+page.svelte` | Admin form: `uiconfig.get()` → edit → `uiconfig.patch(payload)` |
| Lint | `ui/src/lib/wiring-lint.test.ts` | Grep-asserts no hardcoded brand colors (`bg-blue-100` etc.) in source — everything must flow through CSS vars |

## Backend

| Endpoint | View | Method | Notes |
|---|---|---|---|
| `GET /api/v1/uiconfig/` | `papadapi.common.uiconfig_views.UIConfigView` | `get` | Returns config for the requesting user's group |
| `PATCH /api/v1/uiconfig/` | `UIConfigView` | `patch` | Group-admin only |
| Model | `papadapi.common.models.UIConfig` | — | `OneToOneField → Group`, JSON fields for theme tokens |
| Signal | auto-create UIConfig when Group is created | — | Defaults seeded so the first request always succeeds |

## Flow

| User sees / does | Wire / server |
|---|---|
| Loads any route — sees "Loading…" placeholder | `+layout.svelte` mounts; `start()` (`lib/start.ts`) reads `/config.json`, then `auth.me()` and `loadUIConfig()` together. On a phone that was here before, it draws at once from the answers in `api-cache`, and asks all three behind the page |
| (waits) | `GET /auth/users/me/` and `GET /api/v1/uiconfig/` resolve concurrently |
| First paint shows branded tokens (logo, colours, font scale, profile-specific layout) | `+layout.svelte` sets `--brand-primary`, `--brand-accent`, `--font-scale` on `:root`; sets `data-profile`, `data-color-scheme`, `data-voice`; flips `layoutReady = true` so `{@render children()}` runs |

## Flow — admin edit

| User sees / does | Wire / server |
|---|---|
| Navigates to `/settings`, sees form pre-filled with current values, "Loading settings..." until ready | `onMount`: if `$uiConfig` already set → seed form from store; else `uiconfig.get()` → `GET /api/v1/uiconfig/` → `uiConfig.set(data)` |
| Edits any branding / interface / accessibility / player / annotation field, clicks **"Save settings"** (button label flips to **"Saving..."**) | `save()` builds payload, calls `uiconfig.patch(...)` → `PATCH /api/v1/uiconfig/` (group-admin only) |
| Sees green banner **"Settings saved."**; theme changes (logo, colours, font scale, profile) apply in-place with no reload | On 2xx: `uiConfig.set(data)` then re-applies `--brand-primary`, `--brand-accent`, `--font-scale`, `data-profile`, `data-color-scheme`, `data-voice` on `document.documentElement` |
| On failure sees red banner with server `detail` or generic **"Failed to save settings."** | Axios error path: parses `err.response.data.detail`, else fallback string; `saving = false` |

## Gotchas

- **UIConfig is per-group, not per-user** (OneToOneField). Two users in the same group share the theme; an admin's edit affects every member.
- **`data-profile` is load-bearing**: some CSS rules key off `[data-profile="…"]`. Changing the profile name is a breaking change for stylesheets.
- **Brand-token enforcement is a vitest test, not a runtime check** — adding a hardcoded color sneaks through dev and fails CI.
- **Signal runs on Group create**, not on migrate. Groups that pre-existed the UIConfig model need a one-off backfill (already in `migrations/`).
- **Admin edits do not propagate live to other sessions** — `loadUIConfig` runs only on `+layout.svelte` mount (`ui/src/routes/+layout.svelte:21-46`); there is no WebSocket/SSE subscription to UIConfig changes. Other members of the same group keep seeing the previous theme until they reload. The patching admin's own session **DOES** re-apply CSS vars and `data-*` attributes after PATCH succeeds (`ui/src/routes/settings/+page.svelte:215-227`).
- **Settings UI is not internationalised** — every user-visible string in this workflow is a hardcoded English literal; none route through paraglide `m.*()`. The route does not import `$lib/i18n/*` or call any `m.*()`. Strings touched by this workflow:

  | String | File:line | Routed through `m.*()`? |
  |---|---|---|
  | `"Loading…"` (layout placeholder) | `ui/src/routes/+layout.svelte:84` | hardcoded |
  | `"Settings saved."` | `ui/src/routes/settings/+page.svelte:388` | hardcoded |
  | `"Loading settings..."` | `ui/src/routes/settings/+page.svelte:393` | hardcoded |
  | `"Failed to load settings."` | `ui/src/routes/settings/+page.svelte:170` | hardcoded |
  | `"Failed to save settings."` | `ui/src/routes/settings/+page.svelte:232, 234` | hardcoded |
  | `"Branding"` (legend) | `ui/src/routes/settings/+page.svelte:405` | hardcoded |
  | `"Instance name"` | `ui/src/routes/settings/+page.svelte:408` | hardcoded |
  | `"Logo URL"` | `ui/src/routes/settings/+page.svelte:418` | hardcoded |
  | `"Primary colour"` | `ui/src/routes/settings/+page.svelte:431` | hardcoded |
  | `"Accent colour"` | `ui/src/routes/settings/+page.svelte:440` | hardcoded |
  | `"Interface"` (legend) | `ui/src/routes/settings/+page.svelte:451` | hardcoded |
  | `"Interaction profile"` + options `Standard / Icon (low-literacy) / Voice / High contrast` | `ui/src/routes/settings/+page.svelte:454, 459-462` | hardcoded |
  | `"Colour scheme"` + options `Default / Warm / Cool / High contrast` | `ui/src/routes/settings/+page.svelte:466, 471-474` | hardcoded |
  | `"Language (BCP 47)"` | `ui/src/routes/settings/+page.svelte:479` | hardcoded |
  | `"Font scale ({fontScale}x)"` | `ui/src/routes/settings/+page.svelte:490` | hardcoded |
  | `"Icon set (experimental)"` | `ui/src/routes/settings/+page.svelte:502` | hardcoded |
  | `"Accessibility"` (legend) | `ui/src/routes/settings/+page.svelte:515` | hardcoded |
  | `"Enable voice interaction"` | `ui/src/routes/settings/+page.svelte:519` | hardcoded |
  | `"Offline-first mode"` | `ui/src/routes/settings/+page.svelte:524` | hardcoded |
  | `"Player"` (legend) | `ui/src/routes/settings/+page.svelte:530` | hardcoded |
  | `"Skip backward ({skipBackward}s)"` | `ui/src/routes/settings/+page.svelte:534` | hardcoded |
  | `"Skip forward ({skipForward}s)"` | `ui/src/routes/settings/+page.svelte:545` | hardcoded |
  | `"Default quality"` + options `Auto / Low / Medium / High` | `ui/src/routes/settings/+page.svelte:558, 563-566` | hardcoded |
  | `"Show waveform"` | `ui/src/routes/settings/+page.svelte:572` | hardcoded |
  | `"Show transcript"` | `ui/src/routes/settings/+page.svelte:577` | hardcoded |
  | `"Annotations"` (legend) | `ui/src/routes/settings/+page.svelte:583` | hardcoded |
  | `"Time range input"` + options `Slider / Timestamp (MM:SS) / Tap to mark` | `ui/src/routes/settings/+page.svelte:586, 591-593` | hardcoded |
  | `"Allowed annotation types"` | `ui/src/routes/settings/+page.svelte:598` | hardcoded |
  | `"Images"` / `"Audio clips"` / `"Video clips"` / `"Media references"` | `ui/src/routes/settings/+page.svelte:601, 605, 609, 613` | hardcoded |
  | `"Features"` (legend) | `ui/src/routes/settings/+page.svelte:618` | hardcoded |
  | `"Enable exhibit builder"` | `ui/src/routes/settings/+page.svelte:622` | hardcoded |
  | `"Saving..."` / `"Save settings"` (submit button) | `ui/src/routes/settings/+page.svelte:631` | hardcoded |

---
_Doc-vs-code audit: 2026-05-15 — live-update behavior documented; Flow migrated to two-column; i18n row added._
