# 03 — Groups (collections + membership)

Group is the multi-tenant boundary of papadam. Media, annotations, UIConfig, exhibits, and stats all scope to a Group. This workflow covers listing, creating, editing, deleting groups; managing members; and group-level extra-questions used for onboarding.

## Frontend

| Surface | File | Role |
|---|---|---|
| Route | `ui/src/routes/groups/+page.svelte` | Paginated group browser (`groups.list()`) |
| Route | `ui/src/routes/groups/[id]/+page.svelte` | Single-group landing: group meta + first page of media (`archive.list(searchFrom='selected_collections')`) |
| Route | `ui/src/routes/settings/+page.svelte` | Admin: create/edit/delete groups; manage own group members |
| API client | `ui/src/lib/api.ts` `groups` (lines 358–370) | `list`, `get`, `create`, `update`, `delete` only. Management methods (`addUser`, `removeUser`, `addQuestion`, `updateQuestion`, `removeQuestion`) are **not wired** — the backend custom actions have no frontend caller. |
| Store | `ui/src/lib/stores.ts` `selectedGroup`, `selectedGroupDetails` | Currently-loaded group |

## Backend

| Endpoint | Viewset / View | Notes |
|---|---|---|
| `GET /api/v1/group/` | `GroupViewSet.list` | Paginated; respects visibility; light: no members, tags or questions |
| `POST /api/v1/group/` | `GroupViewSet.create` | Authenticated user → admin of new group |
| `GET /api/v1/group/<id>/` | `GroupViewSet.retrieve` | Includes `media_count`, `users_count`, derived `tags` |
| `PATCH /api/v1/group/<id>/` | `GroupManagementViewSet.update` | Group-admin only |
| `POST /api/v1/group/<id>/add_user/` | `GroupManagementViewSet.add_user` | Custom action |
| `POST /api/v1/group/<id>/remove_user/` | `GroupManagementViewSet.remove_user` | Custom action |
| `POST /api/v1/group/<id>/add_question/` | `GroupManagementViewSet.add_question` | Extra-question onboarding |
| `PATCH /api/v1/group/<id>/update_question/` | `GroupManagementViewSet.update_question` | — |
| `DELETE /api/v1/group/<id>/remove_question/` | `GroupManagementViewSet.remove_question` | — |
| `GET /api/v1/grouptaggraph/<id>/` | `GroupTagGraphView` | Returns merged media + annotation tag counts for visualisation |
| Models | `papadapi.common.models.Group`, `Question`, `Tags` | Group has `extra_group_questions`, `extra_group_response` (on Media) |

`GroupSerializer` enriches with `media_count`, `users_count`, and tag aggregates (`_get_group_tags`). The list uses `GroupInListSerializer`; the view counts for it with subqueries.

## Flow — landing on a group

| User sees / does | Wire / server |
|---|---|
| User navigates to `/groups/[id]` | SvelteKit route `ui/src/routes/groups/[id]/+page.svelte` mounts |
| Loading state renders | `Promise.all` dispatched: `groups.get(groupId)` and `archive.list({ searchFrom: 'selected_collections', searchCollections: String(groupId) })` |
| (HTTP) | `GET /api/v1/group/<id>/` → `GroupViewSet.retrieve` |
| (HTTP) | `GET /api/v1/archive/?searchFrom=selected_collections&searchCollections=<id>` |
| Group meta + first page of media renders | `selectedGroup.set(data)`; `groupMediaList.set(media)` |
| User sees `NavBar`, `SearchSort`, media grid | Components hydrate from stores |

## Flow — create group (admin)

| User sees / does | Wire / server |
|---|---|
| User opens `/settings`, sees `"Collections"` heading | `ui/src/routes/settings/+page.svelte` line 638 |
| User clicks `"Create collection"` button | `showCreateForm` toggles (line 643) |
| `"New Collection"` form appears with `Name`, `Description`, `Public` fields | Bound to `newGroupName`, `newGroupDescription`, `newGroupPublic` (lines 649–665) |
| User fills fields, clicks `"Create"` (label flips to `"Creating..."`) | `createGroup()` invoked (line 243) |
| (HTTP) | `groups.create({ name, description, is_public })` → `POST /api/v1/group/` → `GroupViewSet.create` |
| On success: form clears, new group appears in list | `collectionList` re-set from response (lines 251–259) |
| On failure: red banner with server `detail` or fallback `"Failed to create collection."` | `createGroupError` set (lines 263–266) |

## Flow — add user to group

**Status:** partial — backend exists, frontend does not.

| User sees / does | Wire / server |
|---|---|
| User opens `/settings`, navigates to a group row | `ui/src/routes/settings/+page.svelte` renders `{g.users?.length ?? 0} members` (line 747) as **read-only text** |
| User looks for an "Add member" or "Invite user" control | **No control exists.** No input, no picker, no modal, no button is rendered. |
| User wants to type a username and pick from suggestions | Not wired. `ui/src/lib/api.ts` `groups` (lines 358–370) exposes no `addUser` method; no file in `ui/src/` references `users/search`, `addUser`, or `add_user`. |
| (would-be HTTP, if wired) | `GET /api/v1/users/search/?search=<term>` → `SearchUserView` (`api/papadapi/users/views.py:14`) filters `User` by `username/email/first_name/last_name __icontains` (lines 22–27); requires `IsAuthenticated`; no debouncing or pagination shaping on the server — returns the default queryset for empty `search`, filtered queryset otherwise. |
| (would-be HTTP, if wired) | `POST /api/v1/group/add_user/<id>/` → `GroupManagementViewSet.add_user` (`api/papadapi/common/views.py:185`); payload takes user **UUIDs**, not usernames. |
| Empty-state copy when no users match | **N/A — no UI exists to render it.** |

Gap summary: the backend `SearchUserView` is a typeahead-shaped endpoint with no consumer; `groups.add_user`/`remove_user` custom actions have no client method. To wire this surface, the picker, the `api.ts` methods, and the empty/error/loading states must all be authored from scratch.

## Gotchas

- **`GroupViewSet` and `GroupManagementViewSet` are both registered on `group`** — DRF DefaultRouter merges them; the URL surface looks like one resource but the code is split across two classes.
- **`add_user` / `remove_user` payloads** take user IDs (UUID strings), not usernames.
- **`Group` here = papadam Group, not `django.contrib.auth.Group`** — Django's Group model is also imported in legacy code paths; check what's being referenced.
- **`extra_group_response` is JSON on MediaStore**, not on Group — the user's onboarding answers travel with the media item they upload, not their profile.
- **Frontend client surface is narrower than the backend exposes.** `ui/src/lib/api.ts` `groups` (lines 358–370) implements only CRUD. The backend custom actions `add_user`, `remove_user`, `add_question`, `update_question`, `remove_question` and the `/api/v1/users/search/` typeahead have **zero callers** in `ui/src/` (confirmed via grep for `addUser`, `add_user`, `users/search`). Any change to those endpoint shapes today affects only tests and Bruno fixtures, not the running UI.
- **i18n drift in the Collections section.** All user-visible strings in `ui/src/routes/settings/+page.svelte` are hardcoded English literals — none route through paraglide `m.*()`. Representative offenders: `"Collections"` (line 638), `"Create collection"` (line 643), `"New Collection"` (line 649), `"Create"` / `"Creating..."` (line 672), `"No collections yet."` (line 682), `"Confirm delete"` / `"Deleting..."` (line 730), `"Public"` / `"Private"` (line 744). When the add-user picker is built, its empty-state, button labels, and error copy must use `m.*()` from the start to avoid widening this drift.

---
_Doc-vs-code audit: 2026-05-15 — add-user picker UX documented; Flow migrated; i18n row added._
