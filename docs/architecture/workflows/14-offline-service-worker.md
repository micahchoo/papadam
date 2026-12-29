# Workflow: without a network

What a person can do when the network is slow or away, and which file does it.

| The person | What happens | Where |
|---|---|---|
| opens papadam | The page comes from the network within 5 seconds, else from this device, with the scripts that belong to it. | `ui/src/service-worker/index.ts` |
| looks at a page they saw before | The last answer of the server, up to 30 days old. | `api-cache`, same file |
| keeps a collection | The page saves each answer and each file. Files are stored by the uuid, because links expire. A stop halfway goes on later. | `ui/src/lib/keep.ts`, `KeepPanel.svelte` |
| listens to a kept recording | The player looks for the copy first. | `MediaPlayer.svelte`, `AnnotationMedia.svelte` |
| adds a note or a small recording | It waits in the outbox, and goes when the network is back. A bar at the top shows it. | `ui/src/lib/outbox.ts`, `OutboxBar.svelte` |
| uploads a file over 2 MB | It goes in parts and waits for the network while the page is open. A person can send 6000 parts (12 GB) an hour; parts do not count as other writes. | `ui/src/lib/upload-parts.ts` |
| logs out | Every saved answer and kept file goes. What waits in the outbox stays, for this person only. | `clearSession` in `ui/src/lib/api.ts` |

## Rules

- Only a refusal (401) by the server ends a login. A failed request never does.
- Each new thing carries a `uuid` that the phone chose. The server makes it once, however
  often it arrives (`sent_before` in `api/papadapi/common/uploads.py`).
- Nothing leaves the outbox unless the server has it or the person throws it away.
- Files in `_app/immutable/` have a hash in their name. The server lets the browser keep them
  for a year, the service worker takes from the browser what is already there, and a missing
  one is a 404, never the page (`ui/Dockerfile`).
- Two kinds of large scripts are not saved in advance: the player of streams (hls.js) and the
  language files that only `/settings/words` reads. `ui/src/lib/late-scripts.ts` names them. A
  kept collection with spoken notes brings the player, and so does each new version while such
  notes are kept. `ui/tests/late-in-build.ts` fails when a build names them in another way.
- A picture in `ui/static/` is saved on the device unless `NOT_SAVED` in the service worker
  names it. Name it there when no page shows it.
- The page and the service worker share `outbox.ts`, so it must not import page code.

## Gotchas

- Service workers and saved copies exist only at https addresses and at localhost. At a
  plain http address the outbox works, and the first four rows do not.
- Sending while papadam is closed works only in Chromium. Elsewhere it goes at the next opening.
- A large file that was not finished must be chosen again after the page was closed.
- `paths.relative` is false: one saved page serves every address.
- An embedded browser can block service workers. Test with the Chromium of Playwright.
- i18n: all strings are routed (`keep_…`, `outbox_…`, `install_…`).
