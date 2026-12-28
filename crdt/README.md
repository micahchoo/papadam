# papadam/crdt

Y.js WebSocket sync server — real-time collaborative annotation for papadam.

---

## What it does

Every media item in the archive maps to one Y.js document, named by its UUID.
This server:

1. Asks Django, with the JWT of the person, if they may edit this recording (see [Who may enter](#who-may-enter))
2. Loads the saved Y.js binary state from Django on first connection to a document
3. Receives Y.js updates from all connected clients and fans them out
4. Saves the merged state to Django when the last person leaves the document
5. Maintains a Redis connection for future multi-instance awareness fan-out

---

## Environment variables

| Variable | Default | Required | Description |
|---|---|---|---|
| `PORT` | `1234` | no | Port to listen on |
| `CRDT_API_URL` | `http://api:8000` | no | Base URL of the Django API |
| `REDIS_URL` | `redis://redis:6379` | no | Redis URL for pub/sub |
| `CRDT_SERVER_TOKEN` | *(empty)* | **yes in production** | Service-account token used to call the persistence bridge |

If `CRDT_SERVER_TOKEN` is empty the server still runs, but nothing is loaded or
saved, and it logs a warning — Y.js state is not saved between restarts.
Redis connection failure is non-fatal: the server starts with a warning and disables multi-instance awareness.

---

## WebSocket URL format

```
ws://host/<mediaUuid>?token=<jwt>
```

| Parameter | Description |
|---|---|
| `<mediaUuid>` | UUID of the media item in the Django `MediaStore` |
| `token` | The browser's JWT access token |

The server returns:
- `400 Bad Request` if the path is not a UUID, or the token is missing
- `401 Unauthorized` if the JWT is invalid or expired
- `403 Forbidden` if this person may not edit the recording, or it does not exist
- `503 Service Unavailable` if Django does not answer the question

---

## Who may enter

The server has no rule of its own. It asks one question, with the token of the person:

```
GET /api/v1/crdt/<uuid>/may-edit/    → 204 is yes; every other answer is no
```

Yes is for a contributor or a keeper of the collection that holds the recording. An open
document can be read and written, so a listener, or a visitor of a public recording, is
refused. They read the notes through the usual API.

**The question is asked once, at the door.** A person who loses their role, or whose
token expires, keeps reading and writing until they disconnect. The next connection is
refused. To put everybody out at once, restart the service while nobody has unsaved
work: a restart loses what was written since the document was opened.

---

## Persistence bridge

The Django API exposes two endpoints called by the crdt server (not browsers):

```
GET /api/v1/crdt/<uuid>/    → {"state_vector": "<base64>"}, or 404 for a new document
PUT /api/v1/crdt/<uuid>/    ← {"state_vector": "<base64>"}
```

These require `Authorization: Bearer <CRDT_SERVER_TOKEN>`.
The token is a shared machine-to-machine secret — set identically in both services.

If a document cannot be loaded, the server closes its connections (code 1011) and saves
nothing, so an empty document never replaces the stored one. The client keeps its edits
and connects again. If a save fails, the error is logged and there is no second attempt.

---

## Local development

`make setup` from the monorepo root creates `crdt/.env.local` automatically.
To create it manually:

```bash
cat > crdt/.env.local << 'EOF'
PORT=1234
CRDT_API_URL=http://localhost:8000
REDIS_URL=redis://localhost:6379
CRDT_SERVER_TOKEN=local-crdt-dev-token
EOF
```

Start the server:

```bash
cd crdt
npm install
npm run dev
```

The dev script uses Node 22's `--env-file` flag to load `.env.local`.
**Node 22 is required.** Node 20 supports `--env-file` but not `--watch`; Node 18 supports neither.

If you see `getaddrinfo ENOTFOUND redis`:
- `.env.local` is not being loaded, or `REDIS_URL` is not set in it
- Redis is not running — start it with `docker compose -f deploy/dev.yml up -d redis`

The CRDT server is optional for local development.
Annotations save normally via the REST API if it is not running.

---

## Production (Docker)

The crdt server is included in the default `docker-compose.yml` stack — no profile needed.

```bash
# Check it is healthy
docker compose logs crdt
docker compose exec crdt wget -qO- http://localhost:1234/health
```

Expected output from the health endpoint: `{"status":"ok"}`

The container starts after the `api` container is healthy (dependency in compose).
If the API is slow to start, the crdt server may log `getaddrinfo ENOTFOUND api` briefly — this is expected and resolves once the API is ready.

---

## Health check

```
GET /health → 200 {"status":"ok"}
```

All other HTTP paths return 404. WebSocket upgrade is the primary protocol.

---

## Logging

Structured JSON to stdout. Fields: `ts` (ISO8601), `level`, `msg`, and context extras.
Collected by Docker and forwarded to your log aggregator.

---

## Architecture note

See [`../ARCHITECTURE.md`](../ARCHITECTURE.md#crdt-layer) for the Y.js document schema,
offline flow, and what is/is not CRDT-managed.
