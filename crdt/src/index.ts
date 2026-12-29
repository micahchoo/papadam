/**
 * papadam crdt — y-websocket sync server
 *
 * Responsibilities:
 *  1. Ask Django, with the token of the person, if they may edit this recording
 *  2. Load Y.js binary state from Django on first doc access
 *  3. Save Y.js binary state to Django when the last person leaves
 *  4. Redis connection kept for future multi-instance awareness fan-out
 *
 * URL format: ws://host/<mediaUuid>?token=<jwt>
 */

import { createServer } from 'node:http'
import type { IncomingMessage, ServerResponse } from 'node:http'
import { WebSocketServer } from 'ws'
import type { WebSocket } from 'ws'
import * as Y from 'yjs'
import { setPersistence, setupWSConnection } from '@y/websocket-server/utils'
import type { WSSharedDoc } from '@y/websocket-server/utils'
import axios from 'axios'
import { Redis } from 'ioredis'

// ── Config ────────────────────────────────────────────────────────────────────

const PORT = parseInt(process.env['PORT'] ?? '1234', 10)
const API_URL = (process.env['CRDT_API_URL'] ?? 'http://api:8000').replace(/\/$/, '')
const REDIS_URL = process.env['REDIS_URL'] ?? 'redis://redis:6379'
// Service-account token used for server→Django persistence calls (required for state persist)
const SERVER_TOKEN = process.env['CRDT_SERVER_TOKEN'] ?? ''

// ── Logging ───────────────────────────────────────────────────────────────────

function log(
  level: 'info' | 'warn' | 'error',
  msg: string,
  extra?: Record<string, unknown>,
): void {
  process.stdout.write(
    JSON.stringify({ ts: new Date().toISOString(), level, msg, ...extra }) + '\n',
  )
}

// ── Redis ─────────────────────────────────────────────────────────────────────

const redis = new Redis(REDIS_URL, { lazyConnect: true })
redis.on('error', (err: Error) => log('error', 'redis error', { error: err.message }))
void redis.connect().catch(() => log('warn', 'redis unavailable — multi-instance awareness disabled'))

// ── Who may enter ─────────────────────────────────────────────────────────────

/** The reason to refuse this person, or null if they may edit the recording. */
async function refusal(token: string, mediaUuid: string): Promise<string | null> {
  let status = 0
  try {
    const answer = await axios.get(`${API_URL}/api/v1/crdt/${mediaUuid}/may-edit/`, {
      headers: { Authorization: `Bearer ${token}` },
      timeout: 5000,
      validateStatus: () => true,
    })
    status = answer.status
  } catch (err: unknown) {
    log('error', 'permission check failed', { mediaUuid, error: String(err) })
  }
  switch (status) {
    // Only the answer of that address is a yes: another page can answer 200
    case 204:
      return null
    case 401:
      return '401 Unauthorized'
    case 403:
    case 404:
      return '403 Forbidden'
    default:
      return '503 Service Unavailable'
  }
}

// ── Persistence adapter ───────────────────────────────────────────────────────

const stateUrl = (mediaUuid: string): string => `${API_URL}/api/v1/crdt/${mediaUuid}/`
const asServer = {
  headers: { Authorization: `Bearer ${SERVER_TOKEN}` },
  timeout: 10_000,
}

/** The body of the address in Django: JSON, with the bytes in base64. */
interface StoredState {
  state_vector: string
}

/** Documents that hold what Django had. No other may replace it. */
const loaded = new WeakSet<Y.Doc>()

/** The last load or save of each document; the next one waits for it. */
const turns = new Map<string, Promise<void>>()

// A person who opens a document while it is saved must not get the older one
function inTurn(mediaUuid: string, job: () => Promise<void>): Promise<void> {
  const turn = (turns.get(mediaUuid) ?? Promise.resolve()).then(job).finally(() => {
    if (turns.get(mediaUuid) === turn) turns.delete(mediaUuid)
  })
  turns.set(mediaUuid, turn)
  return turn
}

async function load(mediaUuid: string, ydoc: WSSharedDoc): Promise<void> {
  try {
    const { data, status } = await axios.get<StoredState>(stateUrl(mediaUuid), {
      ...asServer,
      // 404: nobody has saved this document before
      validateStatus: (code) => code === 200 || code === 404,
    })
    const state = status === 200 ? Buffer.from(data.state_vector, 'base64') : null
    if (state?.byteLength) Y.applyUpdate(ydoc, state)
    loaded.add(ydoc)
    log('info', 'doc state loaded', { mediaUuid, bytes: state?.byteLength ?? 0 })
  } catch (err: unknown) {
    log('error', 'load failed', { mediaUuid, error: String(err) })
    // What they write could not be saved. A client that is closed tries again
    for (const conn of ydoc.conns.keys()) (conn as WebSocket).close(1011)
  }
}

async function save(mediaUuid: string, ydoc: Y.Doc): Promise<void> {
  if (!loaded.has(ydoc)) return
  const state = Buffer.from(Y.encodeStateAsUpdate(ydoc))
  const body: StoredState = { state_vector: state.toString('base64') }
  try {
    await axios.put(stateUrl(mediaUuid), body, asServer)
    log('info', 'doc state saved', { mediaUuid, bytes: state.byteLength })
  } catch (err: unknown) {
    log('error', 'save failed', { mediaUuid, error: String(err) })
  }
}

// The name of a document is the UUID of its recording
if (SERVER_TOKEN) {
  setPersistence({
    bindState: (mediaUuid, ydoc) => void inTurn(mediaUuid, () => load(mediaUuid, ydoc)),
    writeState: (mediaUuid, ydoc) => inTurn(mediaUuid, () => save(mediaUuid, ydoc)),
    provider: null,
  })
} else {
  log('warn', 'CRDT_SERVER_TOKEN is empty — documents are not saved')
}

// ── Request parsing ───────────────────────────────────────────────────────────

interface UpgradeParams {
  token: string
  mediaUuid: string
}

const UUID_PATH = /^\/([0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12})$/i

function parseUpgradeRequest(req: IncomingMessage): UpgradeParams | null {
  const [path = '', query] = (req.url ?? '').split('?')
  // One recording is one document, in whatever case its UUID is written
  const mediaUuid = UUID_PATH.exec(path)?.[1]?.toLowerCase()
  const token = new URLSearchParams(query).get('token')
  return token && mediaUuid ? { token, mediaUuid } : null
}

// ── WebSocket server ──────────────────────────────────────────────────────────

const wss = new WebSocketServer({ noServer: true })

function join(ws: WebSocket, req: IncomingMessage, mediaUuid: string): void {
  log('info', 'client connected', { mediaUuid })
  setupWSConnection(ws, req, { docName: mediaUuid, gc: true })
  ws.on('close', () => log('info', 'client disconnected', { mediaUuid }))
}

// ── HTTP server (handles WS upgrade with auth) ────────────────────────────────

const httpServer = createServer((req: IncomingMessage, res: ServerResponse) => {
  if (req.url === '/health') {
    res.writeHead(200, { 'Content-Type': 'application/json' })
    res.end('{"status":"ok"}\n')
  } else {
    res.writeHead(404, { 'Content-Type': 'text/plain' })
    res.end('not found\n')
  }
})

httpServer.on('upgrade', (req: IncomingMessage, socket, head) => {
  const params = parseUpgradeRequest(req)
  if (!params) {
    socket.write('HTTP/1.1 400 Bad Request\r\n\r\n')
    socket.destroy()
    return
  }

  // Auth is async — handle in a void IIFE
  void (async () => {
    const refused = await refusal(params.token, params.mediaUuid)
    if (refused) {
      socket.write(`HTTP/1.1 ${refused}\r\n\r\n`)
      socket.destroy()
      return
    }
    wss.handleUpgrade(req, socket, head, (ws) => join(ws, req, params.mediaUuid))
  })()
})

httpServer.listen(PORT, () => {
  log('info', 'crdt server listening', { port: PORT })
})

httpServer.on('error', (err: Error) => {
  log('error', 'http server error', { error: err.message })
  process.exit(1)
})
