# Handoff, 2026-12-27

## Direction from the user (decision inbox, 8 answers)

Finish papadam in full and make it robust. Annoudio stays a separate project.
Build all 19 open feature tickets, and screens for what is built but hidden.
Delete nothing: live co-editing, transcription and statistics stay.
Make private collections truly private, with file links that expire.
Keep a local copy running for the user to test.
Open question, do not act on it: is a real community waiting?

## State

All finished work is on `main` and pushed to GitHub (private repository).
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
   Request limits (`common/throttling.py`): reads 6000 an hour, visitor writes (password attempts too) 100 an hour. Not fixed: `NUM_PROXIES` is not set, so a caller can escape the limit with a false X-Forwarded-For header. The right number depends on the proxies in front of the server.
2. eslint 1, mypy 69, import contracts 3, coverage 77% to 80%, dependency alerts on GitHub.
3. The other approved tickets (`sd list`): custom questions next, then search, tag graph, export, import, statistics, live editing.
   After those: the ideas the user checks in the decision inbox (`answers/ideas`, https://claude.ai/artifact/Qtvp7uJgPqNQfy2rARzYAk).
4. Seen in the browser, not fixed: the site name is dark on dark blue; the service worker fails to register in dev; internal links ignore the subfolder base.
