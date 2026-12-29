# 04 — Media upload (file → HLS)

A person adds a recording, a picture or a document to a collection. The server stores the original, and a background job makes HLS streams of sound and video. The original plays at once; the streams follow.

## Frontend

| Surface | File | Role |
|---|---|---|
| Modal | `ui/src/lib/components/UploadMediaModal.svelte` | File or new recording, name, speaker, tags, questions of the collection. Many files: `ManyUploads.svelte` |
| Route | `ui/src/routes/record/+page.svelte` | Record and send |
| Send | `ui/src/lib/send-recording.ts` `sendRecording` | Chooses the way: one piece, parts, or the outbox |
| Parts | `ui/src/lib/upload-parts.ts` | `sendInParts`, `untilItWorks` |
| Outbox | `ui/src/lib/outbox.ts`, `OutboxBar.svelte` | What waits for the network, and the bar that shows it |
| Service worker | `ui/src/service-worker/index.ts` | Sends the outbox when the browser says that the network is back |
| Job | `ui/src/lib/events.ts` `pollJob` | Asks every 2 seconds |

## Backend

| Endpoint | View | Notes |
|---|---|---|
| `POST /api/v1/uploads/` | `PartialUploadsView` | Name, type and size; gives an id and the size of a part |
| `GET /api/v1/uploads/<id>/` | `PartialUploadView` | Which parts are here. 404 when the upload is finished |
| `PUT /api/v1/uploads/<id>/<number>/` | `UploadPartView` | One part. A part with a wrong length is refused |
| `POST /api/v1/archive/` | `MediaStoreCreateSet.create` | With the file (`upload`) or with `upload_id`. Gives the recording and a `job_id` |
| `POST /api/v1/archive/<uuid>/convert/` | `MediaStoreUpdateSet.convert` | Tries a failed conversion again |
| `GET /api/v1/events/jobs/<job_id>/` | `JobStatusView` | `queued`, `in_progress`, `complete`, `failed`, `not_found` |
| Model | `papadapi.archive.models.MediaStore` | `upload` is the original, `stream_name` the main playlist |

Listeners cannot add. Contributors and keepers can.

**Sizes** (`common/uploads.py`, `upload-parts.ts`, `send-recording.ts`)

| What | Value |
|---|---|
| A file that goes in one request | up to 2 MB |
| One part of a larger file | 2 MB |
| The largest file in parts | 5 GB |
| Parts that nobody finishes are deleted | after 7 days |
| Parts of one person | 6000 an hour; they do not count as writes |
| A file that can wait in the outbox for Wi-Fi | up to 90 MB |

**Conversion** (`archive/conversion.py`, `archive/tasks.py`, `common/ffmpeg.py`)

| | Sound: `convert_to_hls_audio` | Video: `convert_to_hls` |
|---|---|---|
| Streams | 64, 128 and 256 kbit/s, not above the original | short side 240, 360, 480 and 720, not above the original |
| Time for ffmpeg | 1 hour | 6 hours |
| At the same time | beside other jobs | one film; the next one looks again every 30 seconds |

The same job stores the streams under `stream/<uuid>/` and writes `stream_name`, also for the copies of the recording. Then it draws the shape of the sound. A picture or a document has no conversion and no `job_id`.

`media_processing_status` goes `YET_TO_PROCESS` → `PROCESSING_STARTED` → `STREAM_UPLOADING` → `STREAM_COMPLETED`. A failure is `PROCESSING_ERROR` or `STREAM_UPLOAD_ERROR`. A file without a conversion is `MEDIA_UNKNOWN`.

## Flow — upload

| User sees / does | Wire / server |
|---|---|
| Opens "Add a recording", chooses a file, gives a name, clicks "Add" | Without a file or a name: "Give a name and choose a file." |
| Small file: "Sending…" | `POST /api/v1/archive/` with the file |
| Large file: a bar and "{percent}% sent", with a "Stop" button | `POST /api/v1/uploads/`, a `PUT` for each part, then `POST /api/v1/archive/` with `upload_id` |
| The network breaks: "No network. It goes on by itself when the network is back." | It sends the same part again, after 1 second and then up to 30 |
| Stops, and chooses the same file within 7 days: it goes on from there | `localStorage` holds the id; the `GET` says which parts are here |
| "Waiting…", then "Preparing it for playback…", with "The recording has arrived. You can close this window: it is prepared by itself." | The recording is stored and in the list; `pollJob` asks for the job |
| "Done"; the window closes after 1.2 seconds | `complete` |
| "It was saved, but could not be prepared for playback." | `failed` or `not_found` |
| "It was not sent. Please try again." | The server refused it |

The page of the recording plays the original until the stream is there. It does not ask again by itself. If the conversion failed or got stuck, a person who may change the recording sees "This recording is not ready for every phone." and "Try again" (`ConvertAgain.svelte`).

## Flow — no network

This is for a file that goes in one request, and for notes.

| User sees / does | Wire / server |
|---|---|
| Clicks "Add"; the window closes, and a bar at the top of every page says "Waiting to be sent: 1" | No answer, a busy server (408, 429, 5xx) or a login that cannot be renewed now: `createOrWait` puts it into the outbox (IndexedDB) |
| Opens the bar: the list, "Send now", and "Throw away" for each | `OutboxBar.svelte` |
| Nothing to do | `sendWaiting` runs when a page opens, when the network is back, and each minute. In Chromium the service worker also sends when papadam is closed |
| The entry goes away | The server has it. The list of the collection shows it after the page loads again |
| "The server refused it. Perhaps you may no longer add to this collection." | It stays until the person sends it again or throws it away |

A person can choose that recordings go only on Wi-Fi. Then they wait in the same way on mobile data: "Recordings wait for Wi-Fi." "Send now" sends them anyway.

## Gotchas

- **Nothing is made twice.** The phone chooses the `uuid`, and the server gives back what an earlier try made (`sent_before`, `sent_meanwhile`). A finished `upload_id` gives its recording again.
- **Two viewsets share the address `archive/`**: `MediaStoreCreateSet` lists and creates, `MediaStoreUpdateSet` does the rest.
- **A copy shares the files of the original.** Two uploads of the same bytes do not. `erase_files` (`common/bin.py`) deletes a file only when nothing uses it.
- **A conversion that fails does not start again by itself.** `python manage.py convert_missing` queues every recording without a stream.
- **When the queue is away, the upload still succeeds.** `job_id` is empty, and the page of the recording offers to try again.
- **Nobody looks for viruses** in what people upload.
- **i18n:** every text comes from `m.*()`.

---
_Doc-vs-code audit: 2026-12-28_
