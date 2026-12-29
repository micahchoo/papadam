# papadam/deploy

Docker Compose stack for papadam.
Fork of [papad-docker](https://gitlab.com/servelots/papad/papad-docker).

---

To install or update, see [SETUP.md](../SETUP.md): one script does all of it. This page is
about what runs, and about the backup.

## What runs

| Service | What it does |
|---|---|
| `web` | Caddy. The only door: it gets the certificate and sends each address to the right service (`Caddyfile`). |
| `ui` | The pages, as plain files (`../ui`). |
| `api` | Django (`../api`). It also checks the links to the recordings, which expire; `web` then fetches the file from `minio`. |
| `bg-app` | Work in the background: converts recordings, empties the bin, makes the backup. |
| `crdt` | Live editing (`../crdt`). |
| `postgres`, `redis` | The database, and the list of waiting work. |
| `minio`, `minio-init` | The files, in a private bucket. The program is [Silo](https://silo.pgsty.com/docs/), a maintained copy of MinIO, whose own images are gone. Leave `minio` out of `COMPOSE_PROFILES` when you use another S3 store. |
| `docs` | The documentation site, only with `--profile docs`. |

The settings are in `service_config.env`; `.env` points to it, so that `docker compose`
works in this folder without more options. `service_config.env.sample` explains each one.

The site for administrators is at `/nimda/`. To add an administrator:
`docker compose exec api python manage-prod.py createsuperuser`

## Who says where a visitor comes from

A visitor without a login has 100 writes an hour, password attempts included. The limit
counts the address of the visitor. `TRUSTED_PROXIES` in the settings says whose word about
that address counts. `scripts/deploy-setup.sh` writes it, also at an update:

| Kind | `TRUSTED_PROXIES` | Why |
|---|---|---|
| `internet`, `home`, village box | empty: nobody | `web` sees each visitor itself. On a local network everybody has a private address, so a visitor could invent a new one for each password. |
| `proxy`, and each archive of `archives.sh` | `private_ranges` | `web` sees only the other web server. Without its word, all visitors would share one limit. |

- With `proxy`, a person in the same local network who opens `HTTP_PORT` directly can still
  invent an address. To stop that, write the address of your web server, as `web` sees it.
- When you put another web server before an `internet` or `home` archive later, write
  `private_ranges` yourself and run the script again.
- Docker hides the address of a visitor who comes by IPv6, or from this computer. Those
  visitors share one limit.

## A server that still runs MinIO

`scripts/update.sh` makes a backup and then changes to Silo; there is no other step. Silo
reads the files that MinIO stored. MinIO cannot read what Silo stores, so to go back to an
older version you need that backup.

## Backup

`bg-app` makes a backup every night at 01:00 (UTC): the database and every file. It then
restores the database in a second place and checks that each recording has its file. The
administrator sees the result in **Settings → Is everything working?**. Backups stay for 30
days, so something that was erased also leaves the backup after 30 days.

When the storage has lost a file, the backup keeps everything else and says that it is not
complete. All the names are in `last.json`, in the folder of the backup. A file that an earlier
backup has stays in the new ones.

The backup is on the same computer. A fire or a thief takes both, so copy it away each week:

```bash
docker compose cp bg-app:/backups ./papadam-backup       # then copy it to another disk
```

Make one now, and bring one back on a new, empty site:

```bash
docker compose exec bg-app python manage-prod.py backup
docker compose cp ./papadam-backup/. bg-app:/backups
docker compose exec bg-app python manage-prod.py restore_backup
```

`restore_backup` refuses a site that has recordings. The backup may come from an older
version. When the restore fails, the database stays as it was. `./try-backup.sh` proves a
full round on a development computer.

## Take everything out

This writes every collection, the private ones too, as folders with the sound files and two
tables. It opens on any computer, without papadam:

```
docker compose exec bg-app python manage-prod.py take_everything /tmp/everything
docker compose cp bg-app:/tmp/everything ./everything
docker compose exec bg-app rm -r /tmp/everything
```

It needs as much free space as all the files together. A person who only wants their own
collections does it on the site: **Settings, Take out all my collections**.
