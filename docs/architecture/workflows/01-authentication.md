# 01 — Authentication

Login, registration, logout and the silent renewal of a login, with JWT. The page keeps the tokens in `localStorage` and also in IndexedDB, because the service worker cannot read `localStorage`.

## Frontend

| Surface | File | Role |
|---|---|---|
| Route | `ui/src/routes/auth/login/+page.svelte` | Username and password, and the code of the phone for a person who has a second step → `startSession` |
| Route | `ui/src/routes/auth/card/+page.svelte` | Login with a printed card → `startCardSession` |
| Route | `ui/src/routes/auth/register/+page.svelte` | `auth.register`, then `startSession` |
| Route | `ui/src/routes/auth/logout/+page.svelte` | `forgetPerson` (`lib/shared-phone.ts`), then a new page |
| Start | `ui/src/lib/start.ts` `start` | Fills `currentUser`: first from the last visit, then from `auth.me()` |
| API client | `ui/src/lib/api.ts` | `auth`, `startSession`, `clearSession`, `loseSession`, and the interceptor that renews a login after a 401 |
| Tokens | `ui/src/lib/outbox.ts` | `saveTokens`, `forgetTokens`, `renewAccess`. IndexedDB `papadam-outbox`, store `tokens` |
| Store | `ui/src/lib/stores.ts` | `currentUser`, `isAuthenticated`, `canAdd`, `canChange` |

## Backend

| Endpoint | View | Notes |
|---|---|---|
| `POST /auth/jwt/create/` | `LoginView` (`users/second_step.py`) | Gives an access and a refresh token. With a second step and no right code: 401 with `needs: "code"` |
| `POST /auth/jwt/refresh/` | `RenewalView` (`users/renewal.py`) | Gives a new access and a new refresh token; see below |
| `POST /auth/jwt/verify/` | `TokenVerifyView` | No screen uses it |
| `POST /api/v1/card-login/` | `CardLoginView` (`users/login_card.py`) | Login with the secret of a card |
| `POST /auth/users/` | djoser `UserViewSet` | Registration |
| `GET /auth/users/me/` | djoser `UserViewSet.me` | The person, with their collections and roles |
| Model | `papadapi.users.models.User` | The primary key is a UUID |

The password and the account: see [15](15-password-reset.md) and [16](16-account-management.md).

**Lifetimes** (`SIMPLE_JWT` in `api/papadapi/config/common.py`): an access token works for 60 minutes, a refresh token for 7 days. Each renewal gives 7 new days. A new password ends every login that began with the old one.

**What a renewal does.** The old refresh token does not end at once, because the answer can get lost on a bad network. It ends when the new one is used for the first time. Until then the old one gives the same new one again, so one login never becomes two. A copy of a token therefore works until the second renewal of its owner, not the first.

**Limits** (`common/throttling.py`), for each hour:

| What | Who counts | Limit |
|---|---|---|
| Reads | a person, or the address of a visitor | 6000 |
| Writes of a visitor, password attempts included | the address | 100 |
| Writes of a person | the person | 1000 |
| Renewals | the person in the token, because a whole school can share one address | 1000 |

A renewal without a token of this server counts as a write of a visitor. After five wrong codes of the second step, the account accepts no code for 15 minutes.

## Flow — login

| User sees / does | Wire / server |
|---|---|
| Opens `/auth/login`; sees "Log in" | — |
| Leaves a field empty: "Write your username and your password." | — |
| Clicks "Log in"; the button says "Logging in…" | `POST /auth/jwt/create/` |
| With a second step: a field "Code of your phone" appears | 401 with `needs: "code"`; the next try sends the code too |
| — | `startSession` stores the tokens, deletes what the person before left on this device, then `GET /auth/users/me/` |
| Comes to the page in `?next=`, or to the front page | `nextPage` (`lib/next.ts`) allows only pages of this site |
| Wrong password: "The username or the password is wrong." | 401 |
| No network: "The server cannot be reached." | — |

## Flow — silent renewal

| User sees / does | Wire / server |
|---|---|
| Nothing | A request gets a 401 |
| — | `renewAccess` takes a lock, so that pages and service worker take turns. If another one has already renewed, it uses that token |
| — | Else `POST /auth/jwt/refresh/`; both new tokens go to `localStorage` and IndexedDB |
| The action completes | The interceptor sends the request again |
| No network, or a busy server: the action fails, the login stays | Only a 401 ends a login |

The service worker renews only when it sends what waits in the outbox (`sendWaiting`, see [04](04-media-upload.md)). It uses the same `renewAccess`.

## Flow — the login is over

| User sees / does | Wire / server |
|---|---|
| Does something after a week away | The renewal gets a 401 |
| — | `loseSession` deletes the tokens and the saved answers. A kept collection stays, locked, until the same person logs in; on a shared phone it is deleted |
| On a page that opens from a link (a recording, a collection, an exhibit, an invitation …): the page loads again, as for a visitor | `leaveWithoutLogin` |
| Elsewhere, or when a visitor may not see that page: `/auth/login`, and after the login back to the same page | `?next=` holds the address |

If a request belongs to another person than the one who is logged in now, its 401 does not end the new login.

## Flow — logout

| User sees / does | Wire / server |
|---|---|
| Opens `/auth/logout`; sees "Logging out…" | No request: the server is not told |
| Comes to the front page, on a shared phone to the login page | `forgetPerson` deletes the tokens, the saved answers and the kept files. What waits in the outbox stays, under the name of its owner |

A shared phone does this by itself after ten minutes without a touch (`watchQuiet`).

## Flow — registration

| User sees / does | Wire / server |
|---|---|
| Opens `/auth/register`; sees "Make an account" | — |
| Leaves a required field empty: "Write a username, your email and a password." | The names are optional |
| Clicks "Make an account"; the button says "Making your account…" | `POST /auth/users/` |
| Is logged in, and comes to the page in `?next=` or the front page | `startSession` |
| If only the login fails: `/auth/login` | The account exists |
| The server refuses: its messages, each with the name of its field | 400 |
| No network: "The server cannot be reached." | — |

## Gotchas

- **What a person typed is lost** when the login is over: the page loads again, or changes to the login page. No message says why.
- **A user ID is a UUID**, never a number.
- **The djoser addresses begin with `/auth/`**, not `/api/v1/`. `/auth/login` and its siblings are pages; see `deploy/Caddyfile`.
- **i18n:** every text comes from `m.*()`. The messages of the server about a field are shown as they come, in English.

---
_Doc-vs-code audit: 2026-12-28_
