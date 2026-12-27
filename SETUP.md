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

## Behind another web server

Choose `proxy`, then send all of the address to the port that the script shows. In Nginx
Proxy Manager: host `papadam-web`, port `80`, "Websockets Support" on, no special locations.

## Email

People who forget their password need it. Add the `EMAIL_…` lines from
`deploy/service_config.env.sample` to `deploy/service_config.env`, run the script again, and
test:

```bash
cd deploy && docker compose exec api python manage-prod.py sendtestemail you@example.org
```

## Update

```bash
git pull && ./scripts/deploy-setup.sh
```

Your settings and data stay. After an update from a version before December 2026:

1. Everybody logs in once more.
2. Prepare the old recordings once: `docker compose exec bg-app python manage-prod.py convert_missing`
3. If you use another web server, point it at `papadam-web`, as above. The separate
   locations for the API are not needed now.

## When it does not work

| You see | Do this |
|---|---|
| "It did not start" | `cd deploy && docker compose logs api` |
| No https on `internet` | The address must point to this computer, and ports 80 and 443 must be open. See `docker compose logs web`. |
| The microphone does not work | Browsers allow it only at an https address or at `localhost`. |
| Another problem | **Settings → Is everything working?** |

Backups, and how to bring one back: [deploy/README.md](./deploy/README.md).
