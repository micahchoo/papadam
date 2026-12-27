# Handoff, 2026-12-27

## Direction from the user (decision inbox, 8 answers)

Finish papadam in full and make it robust. Annoudio stays a separate project.
Build all 19 open feature tickets, and screens for what is built but hidden.
Delete nothing: live co-editing, transcription and statistics stay.
Make private collections truly private, with file links that expire.
Keep a local copy running for the user to test.
Open question, do not act on it: is a real community waiting?

## State

All work up to 2026-12-27 is in 14 local commits on `main`, approved by the user. Nothing is pushed.
A copy of the work as it was before that day is in `../papadam-backup-2026-12-27/`.
The hook that published images to ghcr.io on every commit is off, with the user's approval. It is now `.git/hooks/post-commit.off`; run `deploy/build-push.sh` by hand to publish.
Do not push: `.github/workflows/deploy-gh-pages.yml` publishes the UI on a push to `main`.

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
Data services: `PG_HOST_PORT=5433 MINIO_HOST_PORT=9002 MINIO_CONSOLE_HOST_PORT=9003 docker compose -p deploy -f deploy/dev.yml up -d`.
Always pass those ports: Portainer uses 9000.

## Next

1. Built and pushed: expiring file links, join, members, roles, password reset, account page. Rules for roles: `common/permissions.py` (API) and `lib/stores.ts` (buttons).
   When you deploy: run the migrations; run `minio-init` once so the bucket becomes private; everybody must log in once (old tokens lack the password mark); every present member becomes a keeper; set the EMAIL_* values, or "forgot password" says that the site cannot send email.
   Accounts made before 2026-12-28 have no email address, because registration dropped it. Their owners must add it on the account page.
   The user approved commits and pushes to `main` (2026-12-28). Keep GitHub load low: push in batches. Pages runs by hand only.
2. eslint 12, mypy 67, import contracts 3, coverage 77% to 80%.
3. Tickets, in this order: join, members, password reset with email, account settings, then the rest (`sd list`).
   After those: the ideas the user checks in the decision inbox (`answers/ideas`, https://claude.ai/artifact/Qtvp7uJgPqNQfy2rARzYAk).
4. Seen in the browser, not fixed: the site name is dark on dark blue; the service worker fails to register in dev; internal links ignore the subfolder base.
