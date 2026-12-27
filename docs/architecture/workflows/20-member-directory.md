# 20 — Member directory / user search

**Status:** partial — API live (`/users/search/`); no user-facing directory route

The backend exposes a typeahead-shaped user-search endpoint. There is **no standalone member-directory page** in the SvelteKit UI today — users cannot browse, list, or look up other members through any route. The only intended consumer is the add-user picker on `/settings` (see `03-groups.md`), and even that picker is not yet built. The endpoint is therefore reachable today only via tests, Bruno fixtures, and admin tooling.

## Frontend

No standalone directory route exists. `ui/src/routes/` contains `auth/`, `annotations/`, `groups/`, `settings/`, `exhibits/` — no `users/`, no `members/`, no `directory/`. A grep of `ui/src/` for `users/search`, `searchUsers`, or `search_user` returns zero callers; the only intended consumer is the add-user picker described in `03-groups.md` (group membership flow), which itself is not wired (`ui/src/lib/api.ts` `groups`, lines 358–370, exposes no `addUser` method).

When the picker is eventually built it will live inside `ui/src/routes/settings/+page.svelte` next to the group rows, not on a dedicated route. There is currently no proposal to surface user profiles, member lists, or a global directory.

## Backend

`SearchUserView` (`api/papadapi/users/views.py:14`) is a DRF `ListModelMixin` + `GenericViewSet`, registered by the project router at `users/search` (`api/papadapi/urls.py:52`):

```python
router.register(r"users/search", SearchUserView, basename="SearchUserRoute")
```

resolving to `GET /api/v1/users/search/`.

- **Permission:** `IsAuthenticated` — any logged-in user, not just admins.
- **Query param:** optional `?search=<term>`. When present, filters `User` by `username | email | first_name | last_name __icontains` (lines 22–27). When absent, returns the **default queryset** (`User.objects.all()`) — i.e. an unfiltered global list, paginated by DRF defaults.
- **Serializer:** `UserSerializer` (`api/papadapi/users/serializers.py:48`) — `fields = ("id", "username", "first_name", "last_name")`, with `username` read-only. **`email` is NOT in the output**, even though it is searched against.
- **No custom pagination, throttling, or ordering** on the view; debouncing is a frontend concern that has not been authored.

## Flow — search for a user (within add-user picker)

**Status:** would-be flow — neither the picker nor the `api.ts` method exists. Documented as the intended shape so the surface is reviewable before authoring.

| User sees / does | Wire / server |
|---|---|
| User opens `/settings`, locates a group row, clicks an "Add member" control | **No control rendered today** (`ui/src/routes/settings/+page.svelte` line 747 shows `{g.users?.length ?? 0} members` as read-only text); the picker must be authored from scratch. |
| User types a query in the picker input (e.g. `"al"`) | Picker debounces (≥250 ms is the convention elsewhere in the UI) and fires a single request per pause. |
| (HTTP, once wired) | `GET /api/v1/users/search/?search=al` → `SearchUserView.get_queryset` filters `username/email/first_name/last_name __icontains` (`api/papadapi/users/views.py:22–27`). Response shape: paginated list of `{id, username, first_name, last_name}` per `UserSerializer`. |
| Dropdown renders matching rows; user clicks one | Picker captures the user's `id` (UUID), not the username. |
| User confirms; row is added to the group | `POST /api/v1/group/add_user/<group_id>/` with the selected UUID (`api/papadapi/common/views.py:185`); see `03-groups.md`. |
| Empty `search` term (e.g. picker opens before typing) | Backend returns **unfiltered global queryset** — every user on the instance, paginated. Picker MUST gate the request on a non-empty query, or render a "type to search" empty state instead of firing the call. |
| No matches | Empty `results` array; picker shows an empty-state. No copy exists today — must be authored using paraglide `m.*()` to avoid widening the i18n drift documented in `03-groups.md`. |

## Gotchas

- **No standalone directory page** — users cannot browse other members today; only resolvable through add-user picker.
- **Privacy:** which user fields does SearchUserView expose? Confirm from serializer (likely username, first_name, last_name, email?). Email leak risk if returned to non-admin querents.
  - Confirmed on inspection: `UserSerializer` exposes **`(id, username, first_name, last_name)` only** — `email` is searched against (`Q(email__icontains=...)`) but **not** returned. The leak risk is therefore the **search-by-email side-channel**: any authenticated user can probe whether a given email exists on the instance by querying `?search=<email>` and observing whether a row comes back. Worth a Q-N before any public-facing surface ships.
- **Empty `?search`** returns the full unfiltered user list (paginated) under `IsAuthenticated`. Today the only callers are tests; once a UI is wired, the client must enforce a non-empty query, and the server should ideally short-circuit empty queries to an empty response rather than dump the user table.
- **No throttling or rate-limiting** on the endpoint — typeahead requests are unbounded per user; consider DRF throttle classes when wiring the picker.
- **i18n:** strings live inside the add-user picker (see 03-groups.md).
- **Cross-link:** the only intended UX consumer is the add-user picker in `03-groups.md` (Flow — add user to group). Changes to `SearchUserView`'s response shape or URL must be reflected there and in `ui/src/lib/api.ts` `groups` once authored.

---
_Doc-vs-code audit: 2026-05-15 — new stub; SearchUserView is API-live but lacks a standalone UX surface._
