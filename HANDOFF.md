# Handoff, 2026-12-27

## Direction from the user (decision inbox, 8 answers)

Finish papadam in full and make it robust. Annoudio stays a separate project.
Build all 19 open feature tickets, and screens for what is built but hidden.
Delete nothing: live co-editing, transcription and statistics stay.
Make private collections truly private, with file links that expire.
Keep a local copy running for the user to test.
Open question, do not act on it: is a real community waiting?

## State

Nothing is committed. The user wants to see the commit list first, then approve it.
A copy of the work as it was before this session is in `../papadam-backup-2026-12-27/`.
Use `uncommitted.patch` and `new-files.tar.gz` there to separate old work from new.
Do not push: `.github/workflows/deploy-gh-pages.yml` publishes the UI on a push to `main`.

Done this session, in the working tree:
- One rule, `visible_groups()` in `common/permissions.py`, decides who can read. Tests: `api/papadapi/tests/test_private_collections.py`.
- New annotations and copied annotations store the collection of their media. Migration `annotate/0015` repairs old rows.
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

1. Commit, after approval.
2. Expiring links. HLS playlists name their segments, so sign segments too, not only the playlist. Then make the bucket private in three compose files and `config/common.py`.
3. eslint 12, mypy 67, import contracts 3, coverage 70% to 80%.
4. Tickets, in this order: join, members, password reset with email, account settings, then the rest (`sd list`).
5. Seen in the browser, not fixed: the site name is dark on dark blue; the service worker fails to register in dev; internal links ignore the subfolder base.
