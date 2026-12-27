# 17 — Notifications

**Status:** not implemented — design needed

Nothing in this workflow exists yet. There is no notification model, no badge, no push subscription, no in-app feed. A user who is replied to, has an exhibit shared with them, or is mentioned in annotation text receives no signal of any kind — they only discover the event by happening back to the page. This doc captures what's missing and what a future implementation must wire up.

## Frontend

| Surface | File | Role |
|---|---|---|
| (missing) Notification bell / counter | would live in `ui/src/lib/components/NavBar.svelte` | No badge, no unread count, no dropdown — `NavBar.svelte` renders only the brand and nav links (`Home`, `Collections`, `Annotations`, `Exhibits`, `Settings`, `Logout`/`Login`). |
| (missing) Notification feed page | would live in `ui/src/routes/notifications/+page.svelte` | Route does not exist. |
| (missing) API client | would live in `ui/src/lib/api.ts` | No `notifications.list` / `notifications.markRead` namespace. |
| (missing) Push subscription bootstrap | would live in `ui/src/service-worker.ts` and a client-side registration helper | SW never calls `self.registration.pushManager.subscribe(...)`. No `push` event handler. No VAPID key plumbing. |
| (missing) Toast / inline surface | would live in a shared store + component | No toast system; transient feedback today is per-component (e.g. `replyError` inline text). |

## Backend

| Surface | File | Role |
|---|---|---|
| (missing) `notifications` Django app | would live at `api/papadapi/notifications/` | No such app — `api/papadapi/` contains only `archive/`, `annotate/`, `exhibit/`, `group/`, `media_relation/`, `common/`, `permissions/`, `papadapi/` (project root), etc. No notification app, no model, no migrations. |
| (missing) `Notification` model | — | No table. No `recipient`, `kind`, `actor`, `target`, `read_at`. |
| (missing) Signal hooks | would attach to `Annotation` post-save (for replies + mentions) and `Exhibit` share/publish events | No `signals.py` wired to emit notifications anywhere. |
| (missing) API endpoints | would live at `/api/v1/notifications/` | `GET` (list), `POST mark-read`, `POST mark-all-read` — none exist. |
| (missing) Web-push transport | would live at `api/papadapi/notifications/push.py` | No `pywebpush` / `django-push-notifications` dependency in `api/requirements/requirements.txt`. No VAPID keys in settings. |
| (missing) Email transport | would reuse Django's email backend | No notification-bearing email template. |

## Flow — receive a reply notification

| User sees / does | Wire / server |
|---|---|
| Posts an annotation on a media item; later, another group member replies to it (08-annotation-replies) | `POST /api/v1/media-relation/replies/<uuid>/` creates a child `Annotation` with `reply_to=<parent_uuid>` |
| **Sees nothing — no notification system.** No badge appears in `NavBar.svelte` (the bar has no badge surface). No browser push lands (service worker has no `push` handler). No email arrives (no signal hook on `Annotation.post_save`). | No-op. The reply lands in the database; the parent author's session is unaware until they revisit the media item and re-render `AnnotationViewer.svelte`, which fetches the thread on expand. |
| Eventually re-opens the media playback page, expands the thread, and stumbles on the reply | `mediaRelation.replies(parent.uuid)` returns the child — this is the only path to discovery today |
| Has no way to filter "annotations replied-to since I last looked" | No `last_read_at` on `Annotation`, no per-user read state anywhere |

## Flow — receive an exhibit-share notification

| User sees / does | Wire / server |
|---|---|
| Belongs to a group; another member publishes an exhibit or flips an existing one to `is_public=true` (10-exhibits) | `POST /api/v1/exhibits/` or `PATCH /api/v1/exhibits/<uuid>/` mutates `Exhibit.is_public` / creates exhibit |
| **Sees nothing — no notification system.** No badge, no push, no email. The Exhibits list page (`/exhibits`) does not show "new since last visit"; there is no `viewed_at` join, no unread filter, no `is_new` flag in the serializer. | No-op. Exhibit lands in DB; visibility is determined entirely by membership + `is_public`, with no per-user freshness signal. |
| Discovers the exhibit only by manually visiting `/exhibits` and recognising an unfamiliar title in the list | `ExhibitListView` returns all visible exhibits sorted by `-created_at` (or current default); user must eyeball the list |
| Has no way to distinguish a brand-new exhibit from one published a year ago beyond reading the date column | No notification, no `NEW` badge, no separator |

## Flow — receive a mention notification

| User sees / does | Wire / server |
|---|---|
| Another user types `@alice` (or similar) into an annotation body via `EditAnnotationModal.svelte` | `POST /api/v1/annotate/annotations/` stores the raw text in `Annotation.annotation_text` |
| **Sees nothing — and mentions are not even a feature.** Annotation text is opaque to the server: no `@username` parser, no mention-extraction, no `Mention` join table. Even a future notification system would first need a mention syntax + parser + resolver. | No-op. The string `@alice` is just characters in `annotation_text`; nothing indexes it, links it, or signals Alice. |
| Alice has no way to find annotations mentioning her | No full-text search endpoint scoped to her handle, no mentions inbox |

## Gotchas

- **No backend notification model** — confirmed via grep. All `notification` hits in the repo are inside `api/.venv/` vendor packages (psycopg LISTEN/NOTIFY, social_core test fixtures, gunicorn systemd readiness). Zero hits in `api/papadapi/`.
- **No frontend badge/counter** — `NavBar.svelte` has 0 notification-related elements: no `<NotificationBell>`, no unread-count span, no aria-live region, no dropdown. The bar is purely nav links + brand.
- **No web push subscription** — service worker (`ui/src/service-worker.ts`) does not call `self.registration.pushManager.subscribe`. No VAPID public key is shipped to the client, no `push` event handler is registered, and no server endpoint exists to receive subscription objects. Designing this implies: VAPID key generation + rotation, subscription storage table, `pywebpush` (or equivalent) dependency, and a per-platform fallback story for iOS Safari (which only delivers web push to installed PWAs).
- **No mention syntax** — even before notifications, the app has no concept of `@username`. Annotation text is a plain TextField with no parser, no autocomplete, no resolver. Mention notifications are a two-layer feature, not one.
- **No read state primitive anywhere** — no `last_read_at` on Annotation, no `viewed_at` on Exhibit, no per-user join tables. Any notification design has to introduce read-tracking from scratch and decide whether it lives on `Notification` rows (per-event) or on `Membership`/profile (per-surface).
- **Signal-vs-explicit-emit decision is open** — Django signals on `Annotation.post_save` are tempting but couple notification generation to ORM internals. An explicit "emit notification" call inside the view/serializer is more testable but easier to forget. Pick one before adding the model.
- **Email transport is the cheapest first cut** — Django already has email config; web push is the expensive one. A v0 that fires email-only on reply/share avoids the VAPID + subscription-store rabbit hole entirely.
- **i18n:** N/A — no UI surface yet. Any future bell / feed / toast must route through `$lib/paraglide/messages` (`m.notifications_*`) from day one — `AnnotationViewer.svelte` is the cautionary tale of a component that pre-dated the paraglide migration and is still half-hardcoded.

---
_Doc-vs-code audit: 2026-05-15 — new stub; notifications not implemented anywhere in the stack.
