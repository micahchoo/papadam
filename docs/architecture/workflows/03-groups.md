# 03 — Groups (collections + membership)

A group is what the screens call a collection. Recordings, notes, exhibits and statistics belong to one. This workflow covers finding, making, changing and closing a collection, its members, and the questions that it asks about each recording.

## Frontend

| Surface | File | Role |
|---|---|---|
| Route | `ui/src/routes/groups/+page.svelte` | "My Collections" and "Discover"; join a collection; `NewCollection` |
| Route | `ui/src/routes/groups/[id]/+page.svelte` | One collection: its recordings, things and to-dos. "Look after" (`?part=care`) opens the tools |
| Component | `MembersPanel.svelte` | Members, roles, search and add, invitation, guest link, leave |
| Component | `CollectionPanel.svelte` | Name and rules, questions (`QuestionsPanel`), close and open again |
| Component | `AskToJoin.svelte` | A person asks to come into a private collection |
| API client | `ui/src/lib/api.ts` `groups`, `users.search`, `invites`, `asks` | One method for each endpoint below |
| Store | `ui/src/lib/stores.ts` `selectedGroup`, `canAdd`, `canChange` | The collection on the screen, and what the person may do there |

## Backend

| Endpoint | View | Notes |
|---|---|---|
| `GET /api/v1/group/` | `GroupViewSet.list` | `?membership=joined`: the own ones. Default: the public ones that the person can join. No members, tags or questions |
| `POST /api/v1/group/` | `GroupViewSet.create` | Any person with an account; becomes its keeper |
| `POST /api/v1/group/<id>/join/` | `GroupViewSet.join` | Public collections only; as contributor |
| `GET /api/v1/group/<id>/` | `GroupManagementViewSet.retrieve` | With members, questions, `media_count`, `users_count` and `tag_pictures` |
| `PATCH /api/v1/group/<id>/` | `GroupManagementViewSet.update` | Name, description, `is_public`, `is_active`, `delete_wait_for` (0 to 365) |
| `DELETE /api/v1/group/<id>/` | `GroupManagementViewSet.destroy` | Closes it and sets `delete_at`; see below |
| `PUT /api/v1/group/add_user/<id>/` | `add_user` | As contributor |
| `PUT /api/v1/group/remove_user/<id>/` | `remove_user` | Also how a person leaves |
| `PUT /api/v1/group/set_role/<id>/` | `set_role` | `listener`, `contributor` or `keeper` |
| `PUT /api/v1/group/{add,update,remove}_question/<id>/` | `add_question`, `update_question`, `remove_question` | Can also change the answers that are there |
| `GET /api/v1/group/taggraph/<id>/` | `GroupTagGraphView` | The tags of recordings and notes, and which meet on the same item |
| `GET /api/v1/users/search/?search=` | `SearchUserView` | Part of a name, or the complete email address. Nothing for an empty search |
| Models | `papadapi.common.models` `Group`, `Membership`, `Question` | `Membership` holds the role |

**Roles** (`common/permissions.py`). A listener reads. A contributor adds, and changes what they made. A keeper changes everything and manages the collection. An administrator manages a collection only when it has no keeper.

**Who may read.** Everyone reads a collection that is public and open, except its private recordings. Members read all of theirs.

## Flow — landing on a collection

| User sees / does | Wire / server |
|---|---|
| Opens `/groups/[id]`; sees "Loading…" | `GET /api/v1/group/<id>/` and the first page of `GET /api/v1/archive/?searchFrom=selected_collections&searchCollections=<id>&order=newest`, at the same time |
| Sees the name, the description and the newest recordings | `selectedGroup`, `groupMediaList` |
| Private, and the person is no member: can ask to come in | 403; `AskToJoin` |
| Else, on a failure: "The collection did not load." | — |

## Flow — make a collection

| User sees / does | Wire / server |
|---|---|
| On `/groups`, opens the form for a new collection; writes a name and a description, and chooses if it is public | `NewCollection.svelte` |
| Saves | `POST /api/v1/group/` |
| Comes to the page of the new collection | `auth.me()` first, for the new role |

## Flow — add a person

| User sees / does | Wire / server |
|---|---|
| As keeper, opens "Look after" → "Members" → "Add a person" | — |
| Types a name; below two letters: "Type at least two letters." | After 300 ms: `GET /api/v1/users/search/?search=` |
| Nobody: "Nobody found. The person needs an account first." | — |
| Clicks "Add"; a member shows "Already a member" | `PUT /api/v1/group/add_user/<id>/` with the UUID of the person |
| On a failure: "That did not work. Please try again." | — |

Other ways in: "Invite with a link" (`common/invites.py`), a question to the keeper (`common/asks.py`), and "Join" for a public collection.

## Flow — close a collection

| User sees / does | Wire / server |
|---|---|
| As keeper, opens "Name and rules of this collection" → "Delete", and confirms | `DELETE /api/v1/group/<id>/` sets `is_active=False` and `delete_at` |
| Sees "Will be erased on {date}. Open it again to keep it." Visitors do not see the collection any more | — |
| "Open again" | `PATCH` with `is_active: true` clears `delete_at` |
| After that date the collection is gone, with all it holds | `erase_closed_collections` (`common/tasks.py`), each night |

`delete_wait_for` is the number of days to wait, but never fewer than 7 (`erase_time` in `common/bin.py`). It counts for deleted recordings and notes too; see [22](22-admin-soft-delete.md).

## Gotchas

- **`GroupViewSet` and `GroupManagementViewSet` share the address `group`.** The first lists, makes and joins; the second does the rest.
- **The last keeper cannot leave**, and cannot take another role: 403.
- **The search for people shows only its first page.**
- **`extra_group_response` is on the recording**, not on the collection or the person: it holds the answers about that recording.
- **This is not `django.contrib.auth.models.Group`.**
- **i18n:** every text comes from `m.*()`.

---
_Doc-vs-code audit: 2026-12-28_
