# 01 — Authentication

JWT-based login, registration, logout, and silent token refresh. Tokens dual-written to `localStorage` + IndexedDB so the service worker can refresh them while the page is offline.

## Frontend

| Surface | File | Role |
|---|---|---|
| Route | `ui/src/routes/auth/login/+page.svelte` | Username/password form → `auth.login` → `auth.me` |
| Route | `ui/src/routes/auth/register/+page.svelte` | Posts to `auth.register` (djoser create user) |
| Route | `ui/src/routes/auth/logout/+page.svelte` | Clears tokens + redirects |
| Layout | `ui/src/routes/+layout.svelte` | On mount: `auth.me()` to hydrate `currentUser`; also listens for `AUTH_EXPIRED` messages from the service worker |
| API client | `ui/src/lib/api.ts` `export const auth` | `login`, `register`, `me`, plus axios interceptor for 401 → refresh → retry (no exported `auth.refresh` — interceptor owns it) |
| Store | `ui/src/lib/stores.ts` `currentUser`, `isAuthenticated` | Reactive auth state |
| Persistence | `syncTokensToIdb` / `clearTokensFromIdb` in `api.ts` | Dual-write JWT to `localStorage` + `papadam-auth/tokens` IndexedDB store |
| Service worker | `ui/src/service-worker.ts` `refreshAccessToken`, `notifyClientsAuthExpired` | Refreshes access token when intercepted requests 401 |

## Backend

| Endpoint | View | Notes |
|---|---|---|
| `POST /auth/jwt/create/` | `rest_framework_simplejwt.TokenObtainPairView` | Issues access + refresh |
| `POST /auth/jwt/refresh/` | `RenewalView` (`users/renewal.py`) | Gives a new access and a new refresh token. The refresh token it was given ends only when the new one is used for the first time, because the answer can get lost on a bad network. Until then the old one gives the same new one again, so a login never becomes two. A copy of a token therefore works until the second renewal of its owner, not the first |
| `POST /auth/jwt/verify/` | `TokenVerifyView` | Used by router guards if needed |
| `POST /auth/users/` | djoser `UserViewSet.create` | Registration |
| `GET /auth/users/me/` | djoser `UserViewSet.me` | Current user details |
| `POST /auth/users/set_password/`, `…reset_password/`, etc. | djoser | Password change/reset workflows (not yet wired in UI) |
| Model | `papadapi.users.models.User` | Custom user with UUID PK |

`SIMPLE_JWT` configuration in `api/papadapi/config/base.py`. Limits (`common/throttling.py`): 100 writes an hour for each visitor address, password attempts included. `POST /auth/jwt/refresh/` counts for the person in the token instead (1000 an hour), because a whole school can share one address. Without a token of this server it counts as a visitor's write.

## Flow — login

| User sees / does | Wire / server |
|---|---|
| Navigates to `/auth/login`; sees header "Sign In" (`login/+page.svelte:46`) | — |
| Types username + password; clicks "Sign In" button (`login/+page.svelte:76`) | — |
| If either field empty: inline error "Username and password are required." (`login/+page.svelte:14`) | — |
| Otherwise button disables, label flips to "Signing in…" (`login/+page.svelte:76`) | `auth.login(username, password)` → `POST /auth/jwt/create/` (`api.ts:340–341`) |
| — | `localStorage.setItem('access_token' / 'refresh_token', …)`; `syncTokensToIdb(access, refresh)` (`login/+page.svelte:21–23`) |
| — | `auth.me()` → `GET /auth/users/me/` (`api.ts:344`) |
| Redirected to `/groups` | `currentUser.set(user)`; `goto('/groups')` (`login/+page.svelte:25–26`) |
| On 401 / bad creds: red banner "Invalid username or password." or backend `detail` (`login/+page.svelte:33`) | — |
| On network down: red banner "Unable to reach the server." (`login/+page.svelte:30`) | — |

## Flow — silent refresh (page open)

| User sees / does | Wire / server |
|---|---|
| Nothing — user keeps interacting with the page | Any authenticated `http.*` call returns `401` |
| — | Response interceptor in `api.ts:304` sets `_retry`; reads `refresh_token` from `localStorage` |
| — | `POST /auth/jwt/refresh/` with `{ refresh }` (`api.ts:317–320`) |
| — | `localStorage.setItem('access_token', data.access)` + `syncTokensToIdb(data.access)` (`api.ts:321–322`) |
| Original action completes silently with the new bearer | `http(original)` replayed with `Authorization: Bearer <new>` (`api.ts:323–324`) |
| If refresh itself 401s: hard redirect to `/auth/login`; any in-flight modal/form state is lost (no toast, no banner) | `clearTokensFromIdb()`; `window.location.href = '/auth/login'` (`api.ts:328–331`) |

## Flow — silent refresh (offline / SW)

| User sees / does | Wire / server |
|---|---|
| Nothing — request is intercepted by the service worker | SW `fetch` handler sees `401` on an upstream response |
| — | `getRefreshToken()` reads `refresh_token` from IndexedDB (`service-worker.ts`) |
| — | `fetch('/auth/jwt/refresh/')` from inside the SW |
| — | `storeAccessToken(newAccess)` writes new access token back to IDB (`service-worker.ts:92`) |
| Original request completes silently with the new bearer | SW replays original `fetch` with `Authorization: Bearer <new>` |
| On refresh failure: see "Flow — auth expired mid-action" below | `notifyClientsAuthExpired()` → `postMessage({ type: 'AUTH_EXPIRED' })` to all clients (`service-worker.ts:99–105`) |

## Flow — auth expired mid-action

Two divergent flows depending on whether the in-page interceptor or the SW caught the 401, and whether refresh succeeded.

### Silent recovery (happy path)

| User sees / does | Wire / server |
|---|---|
| In the middle of any authenticated action (e.g. opening a modal, saving a form) | `http.*` request → `401` |
| Nothing — no spinner change, no toast | Interceptor refreshes per "Flow — silent refresh (page open)"; replays original request |
| Action completes as if nothing happened | — |

### Refresh fails (page-context interceptor)

| User sees / does | Wire / server |
|---|---|
| User triggers an action; brief stall | `POST /auth/jwt/refresh/` returns 401 (or no `refresh_token` present) |
| Hard navigation to `/auth/login` — any in-flight modal closes, unsaved form state in that modal is **lost** (no save-draft, no banner explaining why) | `localStorage.removeItem('access_token' / 'refresh_token')`; `clearTokensFromIdb()`; `window.location.href = '/auth/login'` (`api.ts:328–331`) |
| Login page renders with no contextual message — looks identical to a fresh visit | — |

### Refresh fails (service-worker path)

| User sees / does | Wire / server |
|---|---|
| User is mid-action (often offline or on a flaky network) | SW refresh attempt fails inside `refreshAccessToken` (`service-worker.ts:83–96`) |
| — | SW calls `notifyClientsAuthExpired()` → `postMessage({ type: 'AUTH_EXPIRED' })` to every client (`service-worker.ts:99–105`) |
| — | `+layout.svelte:51–58` `handleSwMessage` matches `type === 'AUTH_EXPIRED'` |
| Client-side `goto('/auth/login')` — any open modal/form state in the SvelteKit page is **lost** (no toast, no banner; the listener clears tokens and stores then navigates) | `localStorage.removeItem('access_token' / 'refresh_token')`; `clearTokensFromIdb()`; `currentUser.set(null)`; `void goto('/auth/login')` |
| Login page renders with no contextual message | — |

State: in both failure branches no user-visible explanation is shown — the redirect itself is the only signal. Confirmed by reading `+layout.svelte:51–58` (no toast/banner emitted) and `api.ts:328–331` (hard `location.href` assignment).

## Flow — registration

**Status:** partial — registration succeeds, but auto-login is **not implemented**. After `POST /auth/users/` returns success, the page calls `goto('/auth/login')` (`register/+page.svelte:28`); the user must then type their credentials and sign in manually. No tokens are issued by the register endpoint, and the page does not call `auth.login` after registration.

| User sees / does | Wire / server |
|---|---|
| Navigates to `/auth/register`; sees header "Create Account" (`register/+page.svelte:51`) | — |
| Fills username, email, password (required) + first/last name (optional, labelled "First name (optional)" / "Last name (optional)" at `register/+page.svelte:79,89`) | — |
| Clicks "Create Account" button (`register/+page.svelte:113`) | — |
| If required fields empty: red banner "Username, email and password are required." (`register/+page.svelte:15`) | — |
| Otherwise button label flips to "Creating account…" (`register/+page.svelte:113`) | `auth.register({ username, email, password, first_name, last_name })` → `POST /auth/users/` (`api.ts:347`; djoser `UserViewSet.create`) |
| On success: redirected to `/auth/login` — user must sign in manually (no auto-login) | `goto('/auth/login')` (`register/+page.svelte:28`) |
| On validation failure: red banner with concatenated `field: messages` per backend response (`register/+page.svelte:35–38`); falls back to "Registration failed." (`:38,41`) | — |
| On network down: red banner "Unable to reach the server." (`register/+page.svelte:32`) | — |

## Gotchas

- **Two token stores, one source of truth contract**: `api.ts` writes both; SW reads only IndexedDB. If `localStorage` and IDB diverge (rare — clearing one but not the other), interceptor and SW will disagree.
- **Custom User PK is UUID** — anywhere that serializes user IDs as ints will break. Check `UserSerializer` consumers.
- **djoser URLs mounted at `^auth/`** (no `api/v1/` prefix). Don't confuse with `/api/v1/users/search/` which is a different surface.
- **Registration auto-login is not implemented** — after register, the page redirects to `/auth/login` and the user must sign in manually. See "Flow — registration" above; live status is partial.
- **Auth-expired UX is silent** — both the in-page interceptor and the SW path redirect to `/auth/login` with no toast/banner explaining why, and any modal/form state at the moment of redirect is lost. If "do not lose user work on session expiry" becomes a requirement, this is where to add a draft-save hook and a contextual message on the login page.
- **i18n:** every user-visible string in the auth workflow is currently **hardcoded English** — none of them route through paraglide `m.*()` from `ui/messages/en.json`. The file does export `nav_login: "Login"` and `nav_logout: "Logout"` for the nav bar, but the auth route components do not consume them.

  Strings touched by this workflow:

  | String | Location | Routed through `m.*()`? |
  |---|---|---|
  | `"Sign In"` (h1) | `ui/src/routes/auth/login/+page.svelte:46` | hardcoded |
  | `"Username"` / `"Password"` labels | `login/+page.svelte:53,62` | hardcoded |
  | `"your username"` / `"••••••••"` placeholders | `login/+page.svelte:58,67` | hardcoded |
  | `"Signing in…"` / `"Sign In"` button | `login/+page.svelte:76` | hardcoded |
  | `"Username and password are required."` | `login/+page.svelte:14` | hardcoded |
  | `"Unable to reach the server."` | `login/+page.svelte:30`, `register/+page.svelte:32` | hardcoded |
  | `"Invalid username or password."` | `login/+page.svelte:33,36` | hardcoded |
  | `"No account? Register"` link copy | `login/+page.svelte:81` | hardcoded |
  | `"Create Account"` (h1 + button) | `register/+page.svelte:51,113` | hardcoded |
  | `"Creating account…"` | `register/+page.svelte:113` | hardcoded |
  | `"Username, email and password are required."` | `register/+page.svelte:15` | hardcoded |
  | `"Registration failed."` | `register/+page.svelte:38,41` | hardcoded |
  | `"First name (optional)"` / `"Last name (optional)"` | `register/+page.svelte:79,89` | hardcoded |
  | `"choose a username"` / `"you@example.com"` placeholders | `register/+page.svelte:63,72` | hardcoded |
  | `"Already registered? Sign in"` link copy | `register/+page.svelte:118` | hardcoded |
  | `nav_login: "Login"` / `nav_logout: "Logout"` | `ui/messages/en.json` (consumed by NavBar, not auth routes) | via `m.*()` |

  `ui/src/lib/api.ts` raises no user-visible strings of its own — all error copy is composed in the route components above.

_Doc-vs-code audit: 2026-05-15 — auth-expired flow added; registration status committed; Flow sections migrated to two-column; i18n row added._
