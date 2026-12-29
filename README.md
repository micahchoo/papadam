# papadam

**An archive that a community makes with its own voices.**

Record a song, a story or a village meeting on a phone. Listen together, and answer at the exact
moment that matters, with your voice or in writing. papadam keeps the recording and the talk about
it in one place, on a server that you own.

<p align="center">
  <img src="docs/images/listen.png" width="24%" alt="A recording with its sound drawn as a wave. A part of it is marked. Below are the buttons Hold to answer and About 0:18 to 0:33.">
  <img src="docs/images/note.png" width="24%" alt="Writing a note about the marked part. Start and end are already filled in.">
  <img src="docs/images/record.png" width="24%" alt="Recording. One large red button says Stop.">
  <img src="docs/images/tamil.png" width="24%" alt="A collection, with all buttons in Tamil.">
</p>

## Why it exists

Most archives are made about people. The person who knows the song often cannot use the catalogue:
it wants typing, a fast network, and English.

papadam starts from the other side:

- **Speaking is enough.** Hold a button and answer with your voice. Nobody has to write.
- **A bad network is normal.** Recordings and notes wait on the phone and go when there is a
  connection. A collection can be kept on the phone and heard without one.
- **An old phone is enough.** It runs in the browser. There is no app store, and a low-data mode
  sends small sound.
- **The speaker decides.** A recording can carry the spoken yes of the speaker, a day on which it
  opens, a warning before a hard story, and a way to ask for it back.

## What you can do with it

| You want to… | In papadam |
| --- | --- |
| **Record** | Touch Record, speak, send. The name and the speaker come after the sound, not before. |
| **Answer a moment** | Draw over the sound, or just press while you listen. The note or the voice stays on that part. |
| **Find a voice again** | Search names, words, notes, speakers, tags and years in one place. |
| **Read along** | Add a transcript, or let the optional Whisper service write one. Touch a line to hear it. |
| **Tell a bigger story** | Put recordings and notes in an exhibit. People can walk through it, and print it as a booklet. |
| **Share** | Send a link or a short clip, put a player on a website, or publish a collection as a podcast. |
| **Look after it** | Choose who listens, who adds and who keeps. Deleted things go to a bin first. |
| **Leave** | Take everything out as files, and bring it into another papadam. |

The screens speak English, Hindi, Kannada and Tamil. The three translations were made by a machine
and still need a speaker to check them. [Corrections are very welcome](https://github.com/micahchoo/papadam/issues).

## Who it is for

Community radio, oral history groups, language keepers, schools, museums that share their
collections with the people in them, and organisations that work with villages.

## Try it

You need a computer or a server with Docker. The script asks a few questions, then starts everything:

```bash
git clone https://github.com/micahchoo/papadam.git
cd papadam
./scripts/deploy-setup.sh
```

| Next step | Guide |
| --- | --- |
| Put it on a server, with HTTPS and backups | [SETUP.md](./SETUP.md) |
| Work on the code | [DEVELOPMENT.md](./DEVELOPMENT.md) |
| Understand how it is built | [ARCHITECTURE.md](./ARCHITECTURE.md) |
| Know where a new feature belongs on the screen | [docs/architecture/places.md](./docs/architecture/places.md) |

---

## For developers

| Folder | What it is |
| --- | --- |
| [`api/`](./api/README.md) | Python 3.12, Django 5.2, PostgreSQL 16, Redis, ARQ for slow work |
| `ui/` | SvelteKit 3, Svelte 5, TypeScript 6. A web app that also works offline |
| [`crdt/`](./crdt/README.md) | Node 24, Yjs. Several people write one text at the same time |
| [`transcribe/`](./transcribe/README.md) | Whisper. Optional |
| `deploy/` | Docker Compose, nginx, Silo (a copy of MinIO) for the files, Caddy for HTTPS |
| `docs/` | MkDocs |

### Backend (api/)

```bash
cd api
python -m venv .venv && source .venv/bin/activate
pip install --require-hashes -r requirements/dev.lock

# Run tests
pytest

# Lint (style + security + architecture contracts)
ruff check .
mypy papadapi/
lint-imports          # enforces dependency direction between Django apps
bandit -r papadapi/

# All checks at once (also run by pre-commit)
pre-commit run --all-files
```

### Frontend (ui/)

```bash
cd ui
npm ci

npm run dev           # dev server
npm run check         # svelte-check + TypeScript
npm run lint          # ESLint (includes architecture boundary enforcement)
npm test              # Vitest unit tests
npm run test:e2e      # Playwright end-to-end tests
npm run test:all      # unit + e2e
```

### CRDT server (crdt/)

```bash
cd crdt
npm ci
npm run dev
npm test              # starts the real server on a free port, with a small copy of the API
```

---

## Where it comes from

papadam is a hard fork of [PLASMA/papad](https://gitlab.com/servelots/papad) by
[Janastu/Servelots](https://janastu.org), developed at [Aruvu Collaboratory](https://aruvu.org).

| Directory     | Forked from                                                                     | Original license |
| ------------- | ------------------------------------------------------------------------------- | ---------------- |
| `api/`        | [papad-api](https://gitlab.com/servelots/papad/papad-api)                       | AGPLv3           |
| `ui/`         | [custom-ui-papad](https://github.com/Aruvu-collab/custom-ui-papad) `custom-ui/` | AGPLv3           |
| `deploy/`     | [papad-docker](https://gitlab.com/servelots/papad/papad-docker)                 | AGPLv3           |
| `docs/`       | [papad-docs](https://gitlab.com/servelots/papad/papad-docs)                     | CC-BY-SA 4.0     |
| `crdt/`       | new                                                                             | AGPLv3           |
| `transcribe/` | new                                                                             | AGPLv3           |

## License

AGPLv3, see [LICENSE](./api/LICENSE). Documentation: CC-BY-SA 4.0.
