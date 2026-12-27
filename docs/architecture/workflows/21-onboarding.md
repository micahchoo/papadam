# 21 — Onboarding (group questions + extra responses)

**Status:** partial — backend model + upload-form glue in place; no standalone onboarding journey.

The data model encodes a per-group "extra questions" feature: a group admin defines questions (`Group.extra_group_questions` M2M → `Question`), and answers are intended to be captured at media-upload time and persisted as a JSON blob on `MediaStore.extra_group_response`. The backend is fully wired (CRUD endpoints, JSON snapshot fields, response-replay on add/update/remove). The frontend exposes the **type** but renders no UI for it — neither the admin question-management surface nor the upload-time question form exists.

## Frontend

| Surface | File | Role |
|---|---|---|
| Type only | `ui/src/lib/api.ts` lines 30–35 (`Question`), 46–47 (`Group.extra_group_questions: Question[]`) | TypeScript surface mirrors the serializer. The field arrives on every `Group` payload but has no rendering consumer. |
| Upload modal | `ui/src/lib/components/UploadMediaModal.svelte` | Renders **only** `name`, `description`, `tags`, file `upload` (labels at lines 136, 146, 155, 170). FormData (lines 76–81) appends `name`, `description`, `tags`, `group`, `upload` — **`extra_group_response` is never appended**. No `{#each}` over `selectedGroupDetails.extra_group_questions`. |
| Settings page | `ui/src/routes/settings/+page.svelte` (852 lines) | `grep -in 'question'` returns **zero hits**. No add/edit/remove-question UI exists. |
| API client | `ui/src/lib/api.ts` `groups` (lines 358–370) | Only `list`, `get`, `create`, `update`, `delete`. No `addQuestion` / `updateQuestion` / `removeQuestion` method. |
| Test fixtures | `ui/src/lib/stores.test.ts:45`, `UploadMediaModal.test.ts:40`, `UploadAnnotationModal.test.ts:40` | All set `extra_group_questions: []` — fixtures encode the empty case; no test covers a populated questions array. |

Verbatim — every place the upload modal touches form state, and `extra_group_response` is absent:

```svelte
// ui/src/lib/components/UploadMediaModal.svelte:76–81
const formData = new FormData();
formData.append('name', mediaName);
formData.append('description', mediaDescription);
formData.append('tags', tags);
formData.append('group', String(selectedGroupId));
formData.append('upload', mediaFile);
```

## Backend

| Endpoint | Viewset / View | Notes |
|---|---|---|
| `PUT /api/v1/group/add_question/<id>/` | `GroupManagementViewSet.add_question` (`api/papadapi/common/views.py:256`) | Creates `Question`, adds to `g.extra_group_questions`. Optional `add_default_value=true` back-fills every existing `MediaStore.extra_group_response` with a default-value blob (lines 268–285). |
| `PUT /api/v1/group/update_question/<id>/` | `GroupManagementViewSet.update_question` (line 295) | Edits the `Question.question` text, then walks every `MediaStore` in the group and rewrites stored response snapshots so the displayed text stays in sync (lines 310–320). |
| `DELETE /api/v1/group/remove_question/<id>/` | `GroupManagementViewSet.remove_question` (line 227) | Removes from M2M. Optional `remove_existing_data=true` strips matching `question_id` entries from every `MediaStore.extra_group_response` (lines 236–247). |
| Model | `api/papadapi/common/models.py:29` `Question` | Fields: `question` (`TextField`), `question_type` (`CharField`, choices `"text" | "number"`), `question_mandatory` (`BooleanField`, default `False`), `group_question` (`BooleanField`, default `True`), `created_by` (`FK → users.User`). |
| Model | `api/papadapi/common/models.py:71` `Group.extra_group_questions` | `ManyToManyField("common.Question")`. |
| Model | `api/papadapi/archive/models.py:78` `MediaStore.extra_group_response` | `JSONField(blank=True, null=True, default=list)` — confirmed `default=list` (callable, not literal). |
| Serializer | `api/papadapi/common/serializers.py:31` `QuestionsSerializer` | Fields: `("id", "question", "question_type", "question_mandatory")`. |
| Serializer | `api/papadapi/common/serializers.py:78`, `:117` | Both `GroupSerializer` and `UpdateGroupSerializer` expose `extra_group_questions = QuestionsSerializer(many=True)` — so every group fetched by the UI carries its questions, ready to render. |

Response blob shape, taken verbatim from the back-fill branch of `add_question` (lines 273–281):

```python
egr.append({
    "question_id": question.id,
    "question": question.question,
    "question_type": question.question_type,
    "question_mandatory": question.question_mandatory,
    "response": data.get("default_value", ""),
})
```

The `question` text is **denormalised into the response blob** — that's why `update_question` walks every MediaStore to rewrite stored snapshots.

## Flow — admin defines group questions

**Status:** backend exists, frontend does not.

| User sees / does | Wire / server |
|---|---|
| Admin opens `/settings`, navigates to a group | `ui/src/routes/settings/+page.svelte` lists groups; **no row, button, or section labelled "Questions" exists** (`grep -in 'question'` → 0 hits). |
| Admin wants to add a custom question (e.g. "Consent given?") | **No control exists.** No input, no question-type picker, no mandatory toggle, no save action. |
| (would-be HTTP, if wired) | `PUT /api/v1/group/add_question/<group_id>/` with body `{ question: string, mandatory: bool, type: "text" | "number", add_default_value?: bool, default_value?: string }` → `GroupManagementViewSet.add_question` (`api/papadapi/common/views.py:256–288`). Backend creates the `Question`, attaches it to the group's M2M, and — if `add_default_value=true` — back-fills every existing `MediaStore.extra_group_response` in the group with a snapshot blob. |
| (would-be HTTP, edit) | `PUT /api/v1/group/update_question/<group_id>/` → rewrites the `Question.question` text **and** rewrites the denormalised text inside every `MediaStore.extra_group_response` in the group. |
| (would-be HTTP, delete) | `DELETE /api/v1/group/remove_question/<group_id>/` with optional `remove_existing_data=true` → strips matching `question_id` entries from every `MediaStore.extra_group_response`. |
| Empty-state / list of existing questions | **N/A — no UI exists to render it.** `selectedGroupDetails.extra_group_questions` is on the wire, payload-side, but no component reads it. |

Gap summary: the entire admin half is server-only. The `Question` model, the M2M, three custom-action endpoints, and three server-side response-replay branches exist; **zero** client code calls them, and no settings UI exposes them.

## Flow — user answers questions on first upload

**Status:** backend ready to receive; frontend does not send.

| User sees / does | Wire / server |
|---|---|
| User opens a group with `extra_group_questions: [...]`, clicks "Upload" | `UploadMediaModal.svelte` opens. `selectedGroupDetails` is in scope (line 6 import); `extra_group_questions` is a property on it (typed at `api.ts:47`). |
| User expects to see the admin-defined questions rendered as form fields | **No fields are rendered.** Modal renders only `name` (line 136), `description` (line 146), `tags` (line 155), file `upload` (line 170). There is no `{#each $selectedGroupDetails.extra_group_questions as q}` block in the file. |
| User fills name/description/tags, picks a file, submits | `formData` (lines 76–81) appends only `name`, `description`, `tags`, `group`, `upload`. **`extra_group_response` is never appended.** `archive.create(formData)` (line 85) → `POST /api/v1/archive/`. |
| Backend receives the create | `MediaStoreCreateSet.create` saves the row; `MediaStore.extra_group_response` falls back to its `default=list` → **`[]`**. No questions were answered; no response blob is recorded. |
| Existing rows back-filled by `add_question` with `add_default_value=true` | Those rows carry blobs from the back-fill — but new uploads after that point continue to land with `[]`. |
| Server-side mandatory check | **None.** The `Question.question_mandatory` flag is stored but no view validates that responses for mandatory questions are present in `extra_group_response` on `POST /api/v1/archive/`. A media row with `question_mandatory=true` questions on the group can be created with `extra_group_response = []` without error. |

Gap summary: the upload-time answer-capture half is also server-only. The data model, JSON column, response-replay logic on edit/delete are all in place; the modal that should render the question fields renders nothing for them and submits a FormData payload that never carries `extra_group_response`.

## Gotchas

- **Responses live on MediaStore, not User** — answering twice on two uploads creates two response blobs. Not a per-user onboarding state.
- **No "onboarding completed" check** — every upload re-asks the questions. There is no `User.onboarded_for_group` flag, no `GroupMembership.onboarded_at`, no server-side check that skips questions for returning uploaders. By design the feature is per-upload, not per-user-per-group.
- **Question text is denormalised into the response blob.** Every `MediaStore.extra_group_response` entry stores `question_id`, `question` (the text), `question_type`, `question_mandatory`, `response`. `update_question` and `remove_question` walk every row in the group to keep snapshots in sync — a question-text edit is a `bulk_update` across the group's media (`api/papadapi/common/views.py:310–320`). Big groups → big writes.
- **`default=list` is a callable, not a literal `[]`.** Confirmed at `api/papadapi/archive/models.py:78` — `JSONField(blank=True, null=True, default=list)`. Avoids the classic Django mutable-default footgun.
- **`question_type` is `"text" | "number"` only.** No date, boolean, enum, multi-select. `api/papadapi/common/models.py:31–34`. Anything richer means a model migration plus serializer choice-list update.
- **`group_question = True` is the default, but unused.** `Question.group_question` (`models.py:41`) is set on every question created via `add_question` (it's the model default) and never read elsewhere in the codebase — appears to be a vestigial discriminator for a "user-level question" vs "group-level question" split that was never built.
- **Server does not enforce `question_mandatory`.** The flag is stored in both the `Question` row and every denormalised response blob, but no view rejects a media create whose `extra_group_response` is missing mandatory entries. A future client-side check would be advisory-only unless backed by serializer validation in `MediaStoreCreateSet`.
- **`update_question` ignores `question_type` and `question_mandatory`.** Body parses only `question_id` and `question` (the text). To change a question's type or mandatory flag you must `remove_question` then `add_question` — there is no in-place toggle.
- **i18n:** question text is **admin-authored** (free-text `TextField`) and therefore not paraglide-routed. Surrounding modal labels (`"Name"`, `"Description"`, `"Tags"`, `"File"`, upload phase copy `"Uploading…"`, `"Queued…"`, `"Converting…"`, `"Complete!"`, `"Upload failed"`, `"Processing failed"`) in `UploadMediaModal.svelte` are **all hardcoded English literals** — neither the file nor the settings page imports paraglide (`grep -E "\bm\.[a-zA-Z_]+\("` returns 0 hits). Whenever the question-rendering loop is finally wired, its empty-state, mandatory-marker (`*`), error copy, and submit-blocked messaging must use `m.*()` from day one to avoid widening the same drift documented in workflows 03 and 04.
- **`MediaCreateResponse` typing has no `extra_group_response` field** — `ui/src/lib/api.ts` archive types do not expose the responses on read either. A future viewer surface (e.g. "show consent answers on this clip") would need a serializer + type addition.

---
_Doc-vs-code audit: 2026-05-15 — new doc covering the extra_group_questions journey end-to-end._
