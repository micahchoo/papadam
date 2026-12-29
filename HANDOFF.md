# Handoff, 2026-12-28

## Direction from the user (decision inbox, 8 answers)

Finish papadam in full and make it robust. Annoudio stays a separate project.
Build all 19 open feature tickets, and screens for what is built but hidden.
Delete nothing: live co-editing, transcription and statistics stay.
Make private collections truly private, with file links that expire.
Keep a local copy running for the user to test.
Open question, do not act on it: is a real community waiting?

## State

All finished work is on `main` and pushed to GitHub (public repository).
A copy of the work as it was before that day is in `../papadam-backup-2026-12-27/`.
The hook that published images to ghcr.io on every commit is off, with the user's approval. It is now `.git/hooks/post-commit.off`; run `deploy/build-push.sh` by hand to publish.
The Pages workflow runs by hand only, so a push publishes nothing.

Done this session, in the working tree:
- One rule, `visible_groups()` in `common/permissions.py`, decides who can read. Tests: `api/papadapi/tests/test_private_collections.py`.
- Copied annotations now take the collection of the copy, so they get its audience. Migration `annotate/0015` repairs old rows. (Commit 6b96520 says this also made replies possible. That is wrong: replies to notes already worked.)
- Tag map and annotation statistics no longer crash on Postgres. Tag search works.
- `/auth/login` opens directly. Only `/auth/jwt` and `/auth/users` go to the API.
- `config.json` loads from deep pages and from a subfolder.
- The ctx_ section is gone from `CLAUDE.md`.

## Second list: 22 ideas, all built

The map of the menu is `docs/architecture/places.md`. A new feature takes its place from there.
- **Things, to-dos** (114, 151, 153, 163, 177): app `api/papadapi/things/`. **Lists** (158, 187): `archive/play_lists.py`.
- **Voices** (112, 117, 121, 173): `MediaStore.turns`, `Annotation.said_again`; `SayAgain.svelte`, `WhoSpeaks.svelte`.
- **Papers** (120, 152, 167), **many at once** (169), **language of a recording** (123): under Look after > Choose, and More.
- **Safer login** (194): `users/second_step.py`. The normal login and `/nimda/` both ask for the code. Lost phone and paper: delete the row in `/nimda/`, Second steps.
- **Own words** (130): `common/own_words.py`. Corrections change no screen until somebody puts the file into `ui/messages/`.
- **Telegram and WhatsApp** (104, 105): `archive/{chats,telegram,whatsapp}.py`, guide `docs/docs/admin/chats.md`. The guest link of a collection is the key. Tested against a stand-in; needs real accounts from the user.
- **Many archives** (191): `scripts/archives.sh`. Each archive is a stack of its own (database, files, passwords); only the door (`deploy/doors/*.caddy`) is shared. Routing and separation proven with a real Compose configuration and a real Caddy; a full second stack was not started.
- **Numbers for a helper** (192): `papadapi/numbers.py`, `/numbers/<token>`, `/me/helped`. The browser of the helper asks each archive itself.

The production build was walked at `/` and in a subfolder: 38 pages, no wrong link, nothing too wide.

## Cost and waiting (2026-12-28)

The user asked to find everything that costs money or time, to have each idea attacked first, and to stop after two rounds without a find. Rounds 12 and 13 found no trips worth saving, so this is finished.

| | Before | After |
|---|---|---|
| Trips to the database, 52 addresses | 4,938 | 153 |
| Data of those answers | 2,412 kB | 781 kB |
| List of 50 public recordings | 2,052 trips | 6 |
| Search for a word | 823 trips | 7 |

`tests/test_lean_recordings.py` and `tests/test_more_of_everything.py` fail when trips grow with the data.

**Rules that came out of it**
- An `$effect` that reads a prop of an object runs again for each new object: put a `$derived` between. Three components had this fault.
- An answer to an earlier search can come last: count the turns (`AddParts.svelte`).
- Long work of the worker runs in `common/long_work.py`, never in `sync_to_async`: that is one thread for all jobs.
- Whoever changes or erases a file asks `common/bin.py` first, and changes every row that has the same file: a copy shares it.
- A renewal gives the same new token until that one is used (`users/renewal.py`). A lost answer logs nobody out.
- The storage server is Silo. MinIO cannot read what Silo wrote, so there is no way back except a backup.
- SQLite checks no lengths and no number sizes. Try a new field on Postgres.

**Refuted with numbers, do not try again:** an index on (created_at, id); ids first and then the rows; a trigram index for the search; removing the eight indexes that look unused; tag suggestions from the 50 most used tags (#94); a renewal before the first requests (with a wrong clock and a lost answer it logs people out); Caddy without keepalive.

**Open, none is urgent**
1. Log out and the removal of a login card do not end a token on the server.
2. The exchange between archives does not carry things, to-dos, exhibits, play lists and tag pictures. A link that is changed or removed at the source stays in the other archive. One database error in one item stops the whole exchange.
3. A copied voice note can lose its sound when the conversion ends within the same 0.1 s: `annotate/signals.py`, needs a transaction and a lock.
4. One account can park about 2 TB of upload parts for a week.
5. On a `proxy` installation a neighbour who opens the port directly can still invent an address. `deploy/nginx` believes the header too.
6. A recording that an owner brought back before #52 although it was withheld is public: in `/nimda/`, filter "withheld: yes, deleted: no".
7. An open link to a file works for 2 to 4 hours after the recording is withheld.
8. The backup lies on the same disk by default. Exports have no end; 7 days would be right, but that deletes data, so the owner decides.
9. `update.sh` never removes old images. A second cleaning of a sound leaves the first clean file.
10. A play list that is open on two devices: the last order wins. The edit of a note: the last one wins.
11. "A to Z" and the filter by kind see only the recordings that are loaded.
12. The menu can count a proposed correction whose recording is gone; the page does not show it (read, not tried).
13. Django wants two old differences in a migration (number of the id, choices of the status). Harmless; take only your own change out of `makemigrations`.
14. Only read, not tried: "Unblock selected media" in `/nimda/` on a recording in the bin leaves its notes in the bin, where they are erased later. Replies to a deleted note are invisible until it is erased. A new collection does not check `delete_wait_for`.
15. Old statements stand in the documents 13, 15, 18 and 20 of `docs/architecture/workflows/` and in its README.

**Not proven:** a real interview video with the smaller video size, real old phones, Safari and Firefox, a real server with https, ARM, a film of 3 GB from start to end, `update.sh` with real Docker, texts in Hindi, Kannada and Tamil read by a speaker.

Unused on purpose, the owner wants to keep it: `Annotation.annotation_structure`, `MediaStoreUploadFileView`, `get_final_tags_count`, `crdt/`, `transcribe/`.

## Packages (modernized 2026-12-28)

- `ui/`: SvelteKit 3, Vite 8, TypeScript 6, Vitest 5. Tailwind stays at 3.4: version 4 needs Chrome 111, and people use old phones. `vite.config.js` pins the oldest browsers; `app.html` has the helpers that they lack.
- An address in the app is `resolve('groups/…')`. `resolve('')` is `/`, so `{resolve('')}/groups` is another website.
- `crdt/`: `@y/websocket-server` is pinned at 0.1.1. Newer versions want yjs 14, which is not finished.
- `api/`: Django stays at 5.2, the long-term version. `requirements/*.lock` is what gets installed, with checksums; `make lock` renews it. Then run `./test-postgres.sh` and `mypy papadapi`.
- A JSON body must be an object (`common/body.py`); the tests share that setting through `config/parsers.py`.
- Not tried: the Pages workflow with its new actions, because a run publishes the site.

## Running copy

http://localhost:5173, accounts from `seed_dev`. It does not start again after a reboot.
Process ids and logs: `~/.local/state/papadam-dev/`.
The worker needs both `DJANGO_SETTINGS_MODULE=papadapi.config.local` and `DJANGO_CONFIGURATION=Local`, or it stops at once. Restart it after a change in a task.
Data services: `PG_HOST_PORT=5433 MINIO_HOST_PORT=9002 MINIO_CONSOLE_HOST_PORT=9003 docker compose -p deploy -f deploy/dev.yml up -d`.
Always pass those ports: Portainer uses 9000.

## Next

1. Built and pushed: expiring file links, join, members, roles, password reset, account page. Rules for roles: `common/permissions.py` (API) and `lib/stores.ts` (buttons).
   When you deploy: run the migrations; run `minio-init` once so the bucket becomes private; everybody must log in once (old tokens lack the password mark); every present member becomes a keeper; set the EMAIL_* values, or "forgot password" says that the site cannot send email.
   Accounts made before 2026-12-28 have no email address, because registration dropped it. Their owners must add it on the account page.
   The user approved commits and pushes to `main` (2026-12-28). Keep GitHub load low: push in batches. Pages runs by hand only.
   Also built: a recording can be for members only (its notes follow it), tags on recordings and notes, copy to another collection, close or delete a collection. Delete closes it at once and the worker erases it after at least 7 days (`common/tasks.py`, daily at 03:00).
   Also built: custom questions (`common/answers.py`), a search page (`/search`), export and import (`importexport/bundle.py`, `importing.py`).
   The old import let any logged-in person copy a file of the server, such as its settings, into a recording. If the public site runs the old code: update it, then change the passwords and keys in its `service_config.env`.
   The old export left copies of recordings in `api/export/`. Nothing uses that folder now. Nobody has deleted it.
   Also built: activity charts (`common/stats.py`), tags panel (`common/tag_graph.py`), change the file or kind of a note, record in the app (`ui/src/lib/recorder.ts`), hold to answer, undo and bin (`common/bin.py`, migrations `archive/0026` and `annotate/0018`), continue where I stopped (`ui/src/lib/resume.ts`), invite by link or QR (`common/invites.py`, `ui/src/lib/qr.ts`), upload in parts (`common/uploads.py`, `ui/src/lib/upload-parts.ts`).
   Also built: spoken consent (61), backup (92, `common/backup.py`, proof `deploy/try-backup.sh`), health page (93, `health.py`), install script (91, `scripts/deploy-setup.sh`), work without a network (81, 82, 85, see `docs/architecture/workflows/14-offline-service-worker.md`).
   The production stack was started from a clean copy for the first time. To try it again, copy the repository and set COMPOSE_PROJECT_NAME; the folder name `deploy` is also the project of the dev containers.
   In production `papadam-web` is now the only door. An installation behind Nginx Proxy Manager must point there after the update.
   The Portainer file was changed only for the backup and was not tried; it still uses published images, which are old.
   Languages (36) are built; the translations need a speaker to read them. Next ideas: the priority 3 ones in `sd list --label idea`.
   Built after that: sharing (75), folders to take out (97), photos lose their place when they are stored (69, `common/photos.py`), speed (12), spoken answers in between (17), cover photo (4), shape of the sound (11, drawn by the worker), labels with codes (73, `/groups/<id>/labels`), a page "For you" (56, `annotate/news.py`; the email waits for a mail provider), a speaker asks for removal without an account (62, `archive/take_back.py`), recordings by speaker (44, field `speaker`) and by the picture of a tag (41, `TagPicture`); both open `/search` with `speaker=` or `tag=`.
   Care (64, 67, 68, 70): `opens_on` keeps `is_public` off, and the hourly job `open_hourly` opens the recording; `licence`; `warning`; a report of a problem is a `TakeBack` with kind `problem`.
   Recording (2, 3, 9): pause, advice when it is too quiet or too loud (`recorder.ts`), cut both ends before sending (`cut_start`, `cut_end`; the server cuts in `archive/cutting.py` without re-encoding).
   Listening (13, 15, 16, 48): `BottomPlayer.svelte` in the layout plays `queue.ts` on every page; the page player hands its sound over in `onleave`; repeat a part; `Favourite` is private (`/archive/<uuid>/favourite/`, `?favourite=1`).
   Talk (22, 26, 27, 28, 29): `annotate/{reactions,changes,to_recording}.py`; a question is open while it has no reply (nothing else is stored); an author decides on a correction, a keeper only when the author cannot; `/talk/<note>` plays all voices. A reply now needs the right to add, as a note does.
   Finding (43, 47, 49): `MediaStore.happened` is a year, a month or a day as text (`archive/when.py`); `SavedSearch` keeps the address of `/search`; a keeper joins double tags in one collection (`annotate/merge_tags.py`).
   Many at once (6, 95, 96, 98): a folder in the upload window (`ManyUploads.svelte`, one after the other, skips what is here); a CSV table per collection (`importexport/table.py`, first a look, then store); a fingerprint for each file, a thirtieth read again each night at 4 (`common/proof.py`); under 20% free disk the administrator hears it in the news and sees the largest recordings.
   Versions (18, 19, 65, 77): `archive/versions.py` with `common/sound_tools.py`. Parts are a list on the recording (`archive/chapters.py`). The clearer sound is a second file, `clean_sound`. A hidden voice is a new recording without the speaker's name, description, photo and melody; the words stay. A short part is made on request and not stored. A shared link takes `?t=<second>`.
   The player: the same recording can get another file or a newly signed link, and the listener stays at their second. Props of an object (`recording.uuid`) run an `$effect` again when the object is replaced: put a `$derived` between.
   Pictures (10, 23, 24, 25): a note points to a place with `xywh=percent:…` after its time (`ui/src/lib/spot.ts`, `SpotLayer.svelte`, `SpotPanel.svelte`); `names_person` marks a name. Paper is turned and cleared on the device (`paper.ts`).
   People (34, 54, 55, 58, 59, 60): `common/{activity,asks}.py`, `users/{hello,login_card}.py`, `archive/guests.py`. A view that adds, changes or removes something must call `write_down()`. A guest's recording is for members until a keeper opens it. A card secret is after `#` in the address, and only its fingerprint is stored. `ui/src/lib/shared-phone.ts` clears everything at log out except its short list of things that belong to the phone.
   Easy use and weak phones (38, 39, 40, 83, 84, 89, 90): a collection has a mark, a colour with a shape and a picture (`common/marks.py`, `ui/src/lib/mark.ts`; the id gives one when no keeper chose). `/settings/phone` holds the choices of this phone (`this-phone.ts`; the Wi-Fi rule is in `outbox.ts`, because the service worker needs it) and a test of the phone (`phone-test.ts`). `/start` is the first visit; its voice is the one of the phone, and many phones have none for Kannada or Tamil. What `class="large-hides"` marks goes away with large letters. The smallest video is 240 lines, "baseline"; older videos get it with `convert_missing --all`.
   Finding (8, 20, 45, 46): what is said is a WebVTT file with rows for the search (`archive/words.py`, model `SpokenLine`); people type it or bring a VTT or SRT file, because no speech model is installed; run `convert_missing` once to index older files. A search answers with `said`, the seconds of the word. `archive/similar.py`. `/compare?a=&b=` runs two players in step (`ui/src/lib/in-step.ts`). `archive/from_link.py` fetches only from public addresses, on usual ports, and checks each redirect.
   Outside (71, 72, 74, 76, 78, 79): an exhibit is a walk (`ExhibitWalk.svelte`), with the voice of a guide for the whole and for each part (`story`, stored through `common/voice.py`), and prints as a booklet at `/exhibits/<uuid>/booklet` (the browser makes the PDF, so it has the letters of each language). `embed.py` is the only page that another website may frame: the Caddyfile leaves `X-Frame-Options` out there only. `podcast.py`: the feed gives lasting addresses that lead to the short-lived file links. `/groups/<id>/screen` plays by itself for an event, without recordings that have a warning. The card login moved to `/api/v1/card-login/`, because the door in production sent `/auth/card/` to the app; `test_outside.py` now checks each server address against the Caddyfile.
   Hidden faces (66): people draw over each face; `common/face_tools.py` reduces the area to nine colours in a new recording, for a video with times. No program looks for faces. Museums (99): `oai.py` answers OAI-PMH 2.0 at `/api/v1/oai/` for everything public, in Dublin Core; a set is `collection-<id>`. `/api/v1/open-file/<uuid>/` is the lasting address of a public file, for others who keep one.
   USB stick (88) and exchange (87): each recording, note and collection has one identity in all archives (`Binnable.world_id`, `Group.origin`). An import into "where it belongs" adds only what is new. `importexport/sync.py`: the archive on the internet gives a code, the other one enters it and asks each hour (minute 35); only new items travel, no changes and no deletions; an erased item does not come back. `SYNC_INSIDE=True` is needed when the other archive is in the own network. Proven between two servers with separate databases on one computer, not between two computers.
   Map (42): `archive/places.py`. The map is a picture that the community drew or chose, so it needs no network and no map company. A spot is stored in percent of the picture: a new picture with another cut moves the spots.
   Update with one click (100): `scripts/update.sh`, one line in the crontab (`--button`) and `papadapi/update.py`. The site only leaves a wish in Redis; the script outside makes a backup, merges, starts, and goes back when the new version does not start and no migration came with it. Tested with a real git and a false docker; not yet on a real server. News are the subjects of `feat:` and `fix:` commits, so write those for people.
   Village box (86): `scripts/village-box.sh` (NetworkManager station at 10.42.0.1, plain http). The production build was walked at a plain http address without internet: record with the phone's own recorder, add, play, log out. Not tried on a real small computer, nor with a real Wi-Fi station. Settings has a sheet for the wall with two codes.
   All 89 checked ideas are built (89 closed tickets). After them:
   - Videos and iPhone photos lose their place too (`common/place_tools.py`: only those bytes change). Old files: `manage-prod.py take_out_places`, once. The track of a sports camera is not found.
   - Behind another web server a visitor could choose the address that the limits count, so password attempts had no limit. The Caddyfile now passes on one address, the real one. Proven with a real Caddy before and after.
   - Every sentence is in Hindi, Kannada and Tamil, also the keeper pages (`messages.test.ts` guards it). No speaker of these languages has checked them.
   - Waiting for the user: new versions of packages against the security alerts (npm; `ws` in the live-editing server matters most), and a mail provider.
   A model with stored files must extend `HoldsFiles` (or `Binnable`), or backup and proof do not know them.
   Not tried: the camera scanner on the login page needs a real phone with BarcodeDetector.
   Keep large scratch trees out of /tmp: it has few file slots left (2026-12-27).
   After an update `convert_missing` also draws the shape of older recordings.
   All ffmpeg work is in `common/ffmpeg.py`. The player uses the converted streams (`stream_url`, main playlist `main.m3u8`).
   After the update run `manage.py convert_missing` once: it queues every recording without a main playlist, also those that failed before.
   Erasing for ever also deletes the stored files that nothing else uses (`common/bin.py`, approved by the owner).
   The worker must restart after an update: its daily job has a new name (`erase_daily`).
   Request limits (`common/throttling.py`): reads 6000 an hour, visitor writes (password attempts too) 100 an hour. Behind which proxy an address is believed: `TRUSTED_PROXIES`, see `deploy/README.md`.
2. coverage 77% to 80%, 21 eslint warnings.
3. The other approved tickets (`sd list`): the design of live editing, then the ideas with label `idea`, priority 2 first.
   After those: the ideas the user checks in the decision inbox (`answers/ideas`, https://claude.ai/artifact/Qtvp7uJgPqNQfy2rARzYAk).
