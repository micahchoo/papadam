# 22 — Bin, undo & withhold

A person who deletes a recording or a note puts it into the bin of its collection. It can come back for at least 7 days; then it is erased. An administrator can also **withhold** an item. Then only an administrator can bring it back, and it is erased only together with its whole collection.

## Frontend

| Surface | File | Role |
|---|---|---|
| Delete | `ui/src/routes/groups/[id]/media/[slug]/+page.svelte`, `AnnotationViewer.svelte` | `archive.delete`, `annotations.delete` |
| Undo | `ui/src/lib/undo.ts` `offerUndo`, `UndoBar.svelte` | "Undo" for 10 seconds after a deletion |
| Bin | `ui/src/lib/components/BinPanel.svelte` | In the collection, under "Look after": what the person may bring back, with the last day |

There is no screen to withhold. Administrators do that at `/nimda/` (Django admin).

## Backend

| Surface | File / endpoint | Notes |
|---|---|---|
| Rules | `papadapi/common/bin.py` `Binnable` | `put_in_bin`, `take_from_bin`. `MediaStore`, `Annotation`, `Thing` and `ToDo` use it |
| Delete | `DELETE /api/v1/archive/<uuid>/`, `DELETE /api/v1/annotate/<uuid>/` | 204 |
| Bring back | `POST /api/v1/archive/<uuid>/restore/`, `POST /api/v1/annotate/<uuid>/restore/` | 404 for an item that is not in the bin |
| List | `GET /api/v1/media-relation/bin/<group_id>/` | `BinView`. A note shows only while its recording is there |
| Erase | `papadapi/common/tasks.py` `erase_daily` → `erase_due` | Each night at 3:00: the rows, then the files that nothing else uses |
| Withhold | `MediaStoreAdmin`, `AnnotationAdmin` | The actions "Withhold selected …" and "Unblock selected …" |

**The marks of an item**

| State | `is_delete` | `delete_at` | `is_instance_admin_withheld` |
|---|---|---|---|
| Visible | no | empty | no |
| In the bin | yes | the time to erase it | no |
| Withheld | yes | empty | yes |
| A note whose recording is withheld | yes | the year 3000 (`WITH_ITS_RECORDING`) | no |

**Who may delete and bring back.** A contributor: what they made. A keeper: everything in the collection. For both, the bin holds only what they may bring back. What an administrator withheld is not in the bin, and `restore` answers 404 to everyone. The notes of a withheld recording wait for it.

**How long.** `delete_wait_for` of the collection, in days, but never fewer than 7 (`erase_time`). The time is fixed at the moment of the deletion.

## Flow — delete and undo

| User sees / does | Wire / server |
|---|---|
| Deletes a recording, and confirms "Delete this recording?" A note goes without a question | `DELETE`; `put_in_bin` sets `is_delete` and `delete_at`. The notes of a recording go with it and get the same time |
| Sees "“{name}” deleted." or "Note deleted.", with "Undo" | The bar stays while the pointer or the keyboard is on it |
| Clicks "Undo" | `POST …/restore/`. With a recording come the notes that went with it. A note that was deleted before stays in the bin |
| On a failure: "That did not work. Please try again." | — |

## Flow — bring back from the bin

| User sees / does | Wire / server |
|---|---|
| Opens the collection → "Look after" → "Bin" | `GET /api/v1/media-relation/bin/<group_id>/` |
| Sees each item with "Erased for ever after {date}" | — |
| Clicks "Put back" | `POST …/restore/`, then the lists load again |

## Flow — admin withholds

| Admin / user sees / does | Wire / server |
|---|---|
| At `/nimda/`, selects recordings and runs "Withhold selected media" | In one transaction the recordings get the marks above, and their notes too. A recording that lay in the bin leaves it |
| A person who has the page open still sees it | The server tells no open page |
| After a reload the recording is gone | 404, the same as for a deleted one |
| An exhibit that shows it stays, with the caption and without the recording | `add_items` (`exhibit/items.py`) gives `null` |
| Admin runs "Unblock selected media" | The recording is visible again, with the notes that went with it. A note that was withheld by itself stays away |

A note alone: "Withhold selected annotation" and "Unblock selected annotation". If its recording is away when the note is unblocked, the note waits and comes back with it.

## Gotchas

- **Lists read only `is_delete`.** No query reads `is_instance_admin_withheld`, so whoever sets it must set `is_delete` too, and clear `delete_at`.
- **`is_instance_group_withheld` is not used.** No code writes or reads it.
- **`put_in_bin` uses `update()`, not `save()`.** What belongs to an item follows through the signals `binned` and `restored`.
- **The admin pages change and delete nothing by hand.** `BaseAdmin` refuses both, and the action `delete_selected` is off. Only the actions above work.
- **Erasing is one look each night**, not a job for each item. `delete_media_post_schedule` and `delete_annotate_post_schedule` are only for old jobs that still wait in a queue.
- **A keeper who agrees to take a recording back** for a speaker (`archive/take_back.py`) puts it into the bin too.
- **A closed collection** is erased with all it holds, also what is withheld; see [03](03-groups.md).
- **i18n:** the texts of the app come from `m.*()`. The admin pages are in English.

---
_Doc-vs-code audit: 2026-12-28_
