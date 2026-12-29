# Put papadam on a server

You need a computer with [Docker](https://docs.docker.com/engine/install/), and nothing else.

```bash
git clone <your-repo-url> papadam && cd papadam
./scripts/deploy-setup.sh
```

It asks a few questions. Press Enter for the answer in `[ ]`.

| Question | Answer |
|---|---|
| Where will people open it? | `internet`: an address that points to this computer; the certificate for https comes by itself. `proxy`: another web server here has the ports 80 and 443. `home`: only on this computer or in this building. |
| The address | For example `songs.example.org`. |
| The name of your archive | Your first collection gets this name. You can change it in the settings. |
| A password for "admin" | At least 10 letters. |

At the end it prints the address. Log in as `admin` and open **Settings → Is everything
working?** to see what is missing. On a new site that is the email, and the first backup.

**Keep a copy of `deploy/service_config.env` in a safe place.** It holds the passwords that
the script made. Without it your data cannot be opened.

## A box for a village, without internet

A small computer (a Raspberry Pi 4 or 5 with 4 GB, or an old laptop) can hold the whole
archive and make its own Wi-Fi. People join it with a phone and open the archive.

1. At a place with internet, connect the computer with a cable. Install Docker and papadam
   as above, but start `sudo ./scripts/village-box.sh` instead. It asks for the name and
   the password of the Wi-Fi.
2. Log in as `admin` at `http://10.42.0.1`. Print **Settings → Sheet for the wall**: one
   code joins the Wi-Fi, the other opens the archive.
3. Carry the box to the village and give it power. It starts by itself.

Good to know:

- Browsers give the microphone only to an https address, and a box without internet cannot
  have one. The button to record then opens the recorder of the phone itself; some phones
  show their files instead. Try it with the phones that people have.
- For the same reason, nothing can be kept on the phone for later.
- A phone can say "no internet on this Wi-Fi". Choose to stay connected.
- To bring new recordings to an archive on the internet, use a USB stick, or give the box a
  cable now and then: in a collection, **More → Share new items with another archive**.
- A computer without its own clock battery shows a wrong time until it has internet once.
- Pull the plug only after `sudo poweroff`, or the last recording can be lost.

## Behind another web server

Choose `proxy`, then send all of the address to the port that the script shows. In Nginx
Proxy Manager: host `papadam-web`, port `80`, "Websockets Support" on, no special locations.

## More archives on one computer

Each community can have its own archive here, with its own name, look, address and people.

```bash
./scripts/archives.sh add river     # asks for the address, the name and a password
./scripts/archives.sh               # shows them all
./scripts/archives.sh stop river    # stops one; everything in it stays
```

- Nothing is shared but the door and the programs. Each archive has its own database, files,
  passwords and backup, so a mistake in one cannot show the recordings of another.
- The first archive must have an address on the internet (`internet` or `proxy`). Each new address
  must point to the same computer.
- `./scripts/update.sh` updates them all, after a backup of each one.
- Each archive runs its own programs, so it needs memory of its own. Look at `docker stats` after the
  first one, before you add ten.
- For one of them, name its settings before a command, in the folder `deploy`:
  `COMPOSE_ENV_FILES=archives/river/service_config.env docker compose logs api`

## Email

People who forget their password need it. Add the `EMAIL_…` lines from
`deploy/service_config.env.sample` to `deploy/service_config.env`, run the script again, and
test:

```bash
cd deploy && docker compose exec api python manage-prod.py sendtestemail you@example.org
```

## Update

```bash
./scripts/update.sh
```

It makes a backup first, then gets the new version and starts it. When the backup fails, it
changes nothing. Only files that the storage has lost do not stop it: everything else is
saved, and **Settings → Is everything working?** tells about them. When the new version does not start, it goes back to the old one, unless
the database was changed already; then it stops and says so. Your settings and data stay.

**With a button on the site**: run `./scripts/update.sh --button` once. It adds one line to
your crontab. The administrator then sees what is new under **Settings → New version**, and
updates with one click. The site cannot change its own programs: it only leaves a wish, and
that line in your crontab does the work. `./scripts/update.sh --no-button` takes it away. After an update from a version before December 2026:

1. Everybody logs in once more.
2. Prepare the old recordings once: `docker compose exec bg-app python manage-prod.py convert_missing`
3. Old photos and videos can still hold the place where they were taken. Take it out once:
   `docker compose exec bg-app python manage-prod.py take_out_places` (with `--look` it only
   counts them). The old files stay in the backup for 30 days.
4. If you use another web server, point it at `papadam-web`, as above. The separate
   locations for the API are not needed now.

## When it does not work

| You see | Do this |
|---|---|
| "It did not start" | `cd deploy && docker compose logs api` |
| No https on `internet` | The address must point to this computer, and ports 80 and 443 must be open. See `docker compose logs web`. |
| The microphone does not work | Browsers allow it only at an https address or at `localhost`. |
| Another problem | **Settings → Is everything working?** |

Backups, and how to bring one back: [deploy/README.md](./deploy/README.md).
