# 22 — Admin soft-delete & restore

**Status:** partial — soft-delete is data-model-only; no admin-facing restore UX.

User-initiated soft-delete on media or annotations flips `is_delete=True` and schedules a delayed hard-delete via ARQ. Instance admins can additionally **withhold** rows from the public surface. Neither the recovery (restore) flow nor the withhold flow is exposed in the SvelteKit app — both live entirely behind the Django admin at `/nimda/`.

## Frontend

| Surface | File | Role |
|---|---|---|
| (none) | — | **No in-app admin route.** Restore / withhold is performed via the Django admin (`/nimda/`) only. The SvelteKit app has no `/admin`, `/moderate`, `/restore`, or "trash" view — `grep -rn 'admin\|moderate\|withhold\|restore' ui/src/` finds no admin/moderation surface, only `vi.restoreAllMocks()` in a test. |
| User delete UI | `ui/src/routes/archive/[uuid]/+page.svelte`, `ui/src/lib/components/EditAnnotationModal.svelte` | The **causes** of soft-delete: `archive.delete(uuid)` / `annotations.delete(uuid)`. After delete the row is gone from the user's view; the app does not surface that it is recoverable. |
| API client | `ui/src/lib/api.ts` `archive.delete`, `annotations.delete` | `DELETE /api/v1/archive/<uuid>/` and `DELETE /api/v1/annotate/<uuid>/`. Returns `204`. |

## Backend

| Surface | File / endpoint | Notes |
|---|---|---|
| Flag | `papadapi.archive.models.MediaStore.is_delete` (line 79, `BooleanField`, default `False`) | `_("User requested soft delete ?")` |
| Flag | `papadapi.archive.models.MediaStore.is_instance_admin_withheld` (line 80) | `_("withheld by instance admin?")` |
| Flag | `papadapi.archive.models.MediaStore.is_instance_group_withheld` (line 83) | `_("withheld by group admin?")` |
| Flag | `papadapi.annotate.models.Annotation.is_delete` (line 81) | `_("Soft Deleted ?")` |
| Flag | `papadapi.annotate.models.Annotation.is_instance_admin_withheld` (line 82) | (same semantics) |
| Flag | `papadapi.annotate.models.Annotation.is_instance_group_withheld` (line 111) | (same semantics) |
| Soft-delete handler | `papadapi.archive.views.MediaStoreViewSet.perform_destroy` (line 113–124) | Sets `instance.is_delete=True`, enqueues `delete_media_post_schedule` |
| Soft-delete handler | `papadapi.annotate.views.AnnotationViewSet.perform_destroy` (line 186–199) | Sets `instance.is_delete=True`, enqueues `delete_annotate_post_schedule` |
| Hard-delete task | `papadapi.archive.tasks.delete_media_post_schedule` (line 72) | `MediaStore.objects.filter(id=media_id).adelete()`; logs `media_deleted` on hit, `media_delete_noop` if already gone |
| Hard-delete task | `papadapi.annotate.tasks.delete_annotate_post_schedule` | (symmetric for annotations) |
| Queue helper | `papadapi.queue.enqueue_after("delete_media_post_schedule", id, delay=...)` | Wraps async ARQ enqueue for sync Django views |
| Retention | `MediaStore.group.delete_wait_for: int` (days, per-group) | `if delete_wait_for == 0: delay=10` (seconds); else `delay=timedelta(days=delete_wait_for)`. **Configured per-group, not per-instance** — there is no global `MEDIA_SOFT_DELETE_DAYS` setting. |
| Read filter | `is_delete=False` everywhere | `archive/views.py:206`, `annotate/views.py:49,82,135,148,208,224,238,248`. **No queryset filters on `is_instance_admin_withheld` / `is_instance_group_withheld`** — withhold relies on co-writing `is_delete=True` (see admin action). |
| Django admin | `papadapi.archive.admin.MediaStoreAdmin`, `papadapi.annotate.admin.AnnotationAdmin` | `list_filter` includes `is_delete` and `is_instance_admin_withheld`, so admins can pivot the change-list to find soft-deleted or withheld rows. `admin.site.disable_action("delete_selected")` is set — the bulk hard-delete action is removed; only the custom withhold/unblock actions are exposed. |
| Admin actions | `admin_withhold_media` / `admin_unblock_media`, `admin_withhold_annotation` / `admin_unblock_annotation` | Withhold sets **both** `is_instance_admin_withheld=True` **and** `is_delete=True`, and clears `delete_at`, so that an item that lay in the bin can no longer be taken back by its owner or erased. Unblock clears **both** to `False`. The media actions take the notes of the recording along (`binned` / `restored` with `delete_at=WITH_ITS_RECORDING`), because lists show a note by its own marks. |
| Admin URL | `papadapi/urls.py:155` `path("nimda/", admin.site.urls)` | The Django admin is mounted at `/nimda/` (obfuscated default). No other restore surface. |

## Flow — admin restores soft-deleted media

| Admin sees / does | Wire / server |
|---|---|
| Visits `/nimda/` (Django admin), logs in with a staff account | Django session auth; the SvelteKit JWT is not used here. |
| Opens **Archive → Media stores**; default change-list hides nothing structural but the admin can use the `is_delete` filter sidebar to narrow to soft-deleted rows | Change-list query is `MediaStore.objects.all()` (admin uses the unfiltered manager); `list_filter = ("group", "is_delete", "is_instance_admin_withheld")` adds the sidebar facet. |
| Clicks `Yes` under "Soft Deleted ?"; sees soft-deleted rows. Opens the target row | Standard Django admin `change_view` |
| Unchecks `is_delete` on the change form, clicks `Save` | `MediaStoreAdmin` form save → `instance.is_delete=False`, `instance.save()` |
| Row immediately reappears in the SvelteKit app for any user with read access | Frontend queries (e.g. `GET /api/v1/archive/`) filter `is_delete=False` — the row now passes that predicate again |
| **No re-enqueue / dequeue of the ARQ job** | The previously-enqueued `delete_media_post_schedule` is **still in the queue**. When it fires it will hard-delete the row (since the task's filter is `MediaStore.objects.filter(id=media_id).adelete()` — no `is_delete` check). See Gotchas. |

## Flow — admin withholds (instance-admin)

| Admin / user sees / does | Wire / server |
|---|---|
| Admin visits `/nimda/` → **Archive → Media stores**, selects one or more rows, picks action `"Withhold selected media"` from the dropdown, clicks `Go` | `admin_withhold_media(request, queryset)` runs |
| Admin sees green success banner `"selected media successfully withheld"` | One UPDATE sets `is_instance_admin_withheld=True` and `is_delete=True`; the notes of the recording are hidden in the same transaction; `message_user(..., messages.SUCCESS)` |
| **A user who was already viewing the media at the moment of withhold:** the open page keeps rendering — the SvelteKit route does not subscribe to any "row withdrawn" event. Stale page persists until the user navigates, refreshes, or triggers a refetch. | No push channel. `events.*` does not cover row-level visibility transitions. |
| Same user clicks reload / navigates back to the listing / opens any new tab | Next API call (`GET /api/v1/archive/<uuid>/` or `GET /api/v1/archive/`) — server filters `is_delete=False`. The row is **not 403** — it is **404 / absent**, the same as a hard-deleted row, because withhold piggybacks on `is_delete=True`. The frontend cannot distinguish "withheld by admin" from "deleted by owner" from "hard-gone" — all three present identically. |
| Any anon viewer hitting an exhibit that referenced the withheld media | Per `10-exhibits.md` anon-viewer flow: per-block `archive.get(uuid)` 404s, frontend swallows in `try/catch`, renders `"Media not available (uuid: …)"` placeholder. The block's caption still renders unconditionally — same leak as the private-block case. |
| Admin later wants to reverse: picks `"Unblock selected media"` action | One UPDATE clears both flags — the row becomes visible again, with the notes that went with it. A note that was removed before stays removed. Same ARQ-still-scheduled hazard as the restore flow above. |

## Gotchas

- **Hard-delete retention window is per-group, not global** — `MediaStore.group.delete_wait_for` (int days). `0` → 10-second grace (effectively immediate); `N>0` → `timedelta(days=N)`. There is **no instance-wide default**, no `MEDIA_SOFT_DELETE_DAYS` setting; each group carries its own window. New groups inherit whatever the create form / fixture supplies for that column. **Configurable per-ARQ-job at enqueue time** — once the job is in Redis, the delay is fixed; changing `delete_wait_for` on the group later does not reschedule queued jobs.
- **Restoring an `is_delete=False` row does NOT cancel the queued hard-delete.** `delete_media_post_schedule` runs `MediaStore.objects.filter(id=media_id).adelete()` — it does **not** re-check `is_delete`. A row restored via the Django admin within the grace window will still be hard-deleted when the ARQ job fires. The task only logs `media_delete_noop` if the row is already gone — there is no "skip because un-deleted" branch. **Restoring a row within `delete_wait_for` days is unsafe** without also flushing the ARQ job by hand. No tooling exists for that flush.
- **No "restore" or "undelete" button in the app** — Django admin only. The SvelteKit app does not surface that a deletion is recoverable; users who delete have no in-app affordance to undo, even within the grace window. There is no trash view, no `is_delete=True` listing, no "recently deleted" tab.
- **Withhold piggybacks on `is_delete`** — `admin_withhold_media` sets both `is_instance_admin_withheld=True` **and** `is_delete=True`. The only enforcement of withhold is via the `is_delete=False` filter that's already present everywhere. The `is_instance_admin_withheld` flag itself is **never read in a queryset** — `grep -rn 'is_instance_admin_withheld' api/papadapi/` finds it only in model definitions, admin `list_display` / `list_filter` / `admin.action` bodies, and migrations. **If a future change writes `is_instance_admin_withheld=True` without also writing `is_delete=True`, the row stays public.** That's a load-bearing coupling with no test.
- **Withhold also enqueues a hard-delete.** Because withhold sets `is_delete=True`, the next user-initiated `destroy` flow path is **not** taken — `queryset.update` is a raw SQL UPDATE that bypasses `perform_destroy`, so **no ARQ job is enqueued** by the withhold action itself. The row will stay soft-deleted indefinitely (until manually unblocked or until something else triggers a hard-delete). Verify before relying on this for compliance retention — there is no audit log of withhold events beyond Django admin's built-in `LogEntry`.
- **`is_instance_group_withheld` is dead code today.** Defined on both models, never written by any code path, never filtered against. Reserved for a "group admin can hide a row from public view without instance-admin power" surface that does not exist yet.
- **Withhold cascades to references** — exhibits and annotations pointing at a withheld media surface as "missing" placeholders to anon / read-only viewers (see `10-exhibits.md` Flow — anon viewer hits a private block). Captions on those exhibit blocks still render — the caller cannot distinguish withheld-by-admin from soft-deleted-by-owner from gone-forever.
- **Mid-session viewer experience is "no feedback."** A user actively viewing the page at withhold time keeps seeing the stale render until they navigate or refetch — there is no server push, no WebSocket invalidation, no banner. First failure surfaces as a 404 on the next data fetch (e.g. nav back to listing). No "this media has been removed by an administrator" message; it presents identically to any other not-found.
- **`disable_action("delete_selected")` is a load-bearing safety.** `papadapi/archive/admin.py:52` removes the Django admin's default bulk hard-delete. Re-enabling it (or registering a new admin module that doesn't inherit this disable) would expose a one-click bypass of the soft-delete pipeline entirely. Document this if a new `ModelAdmin` is added.
- **i18n:** N/A — only the Django admin surfaces these states; admin strings (`"Withhold selected media"`, `"selected media successfully withheld"`, `"selected meida successfully unblocked"` [sic, typo in code]) are hardcoded English in `archive/admin.py` and `annotate/admin.py` and are not routed through the SvelteKit paraglide `m.*()` pipeline. Restore / withhold has no user-facing copy in the app to translate.

---
_Doc-vs-code audit: 2026-05-15 — new doc; soft-delete restore is Django-admin-only._
