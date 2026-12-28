/**
 * The real server, with a small copy of the API behind it. What each person may
 * do is the rule of the API (api/papadapi/crdt/tests/test_who.py); here is
 * whether the server asks for it, and obeys.
 */
import assert from 'node:assert/strict'
import { spawn } from 'node:child_process'
import type { ChildProcess } from 'node:child_process'
import { randomUUID } from 'node:crypto'
import { once } from 'node:events'
import { createServer } from 'node:http'
import type { AddressInfo } from 'node:net'
import { after, before, beforeEach, test } from 'node:test'
import { setTimeout as wait } from 'node:timers/promises'
import { WebSocket } from 'ws'
import * as Y from 'yjs'

const SECRET = 'secret-of-the-two-servers'
const PUBLIC_COLLECTION = 'open'

/** Who may edit which recording, and the documents that the API keeps. */
let editors: Record<string, string[]> = {}
let stored: Record<string, string> = {}
let apiFails = false
/** Milliseconds before the API answers a save. */
let slowSave = 0

const api = createServer(async (req, res) => {
  const body = (await req.toArray()).join('')
  const token = req.headers.authorization?.replace('Bearer ', '') ?? ''
  const answer = (status: number, data?: unknown): void => {
    res.writeHead(status, { 'Content-Type': 'application/json' })
    res.end(data === undefined ? undefined : JSON.stringify(data))
  }
  const [, uuid = '', question] =
    /^\/api\/v1\/crdt\/([0-9a-f-]{36})\/(may-edit\/)?$/.exec(req.url ?? '') ?? []

  if (question) {
    if (token === 'expired') return answer(401)
    if (token === 'api-is-broken') return answer(500)
    if (!editors[uuid]) return answer(404)
    return answer(editors[uuid].includes(token) ? 204 : 403)
  }
  if (uuid && token === SECRET) {
    if (apiFails) return answer(500)
    if (req.method === 'PUT') {
      if (req.headers['content-type'] !== 'application/json') return answer(415)
      await wait(slowSave)
      stored[uuid] = (JSON.parse(body) as { state_vector: string }).state_vector
      return answer(200)
    }
    return stored[uuid] ? answer(200, { state_vector: stored[uuid] }) : answer(404)
  }
  // Every person has a login, and may read the collection that is public
  if (req.url === '/auth/users/me/') return answer(200, { id: 1, username: token })
  if (req.url === `/api/v1/group/${PUBLIC_COLLECTION}/`) return answer(200, {})
  return answer(404)
})

let server: ChildProcess
let address = ''

async function freePort(): Promise<number> {
  const probe = createServer().listen(0, '127.0.0.1')
  await once(probe, 'listening')
  const { port } = probe.address() as AddressInfo
  probe.close()
  await once(probe, 'close')
  return port
}

/** Wait until it is so, for five seconds at most. */
async function until(isSo: () => boolean | Promise<boolean>, what: string): Promise<void> {
  for (let i = 0; i < 100; i++) {
    if (await isSo()) return
    await wait(50)
  }
  assert.fail(`it never came: ${what}`)
}

before(async () => {
  api.listen(0, '127.0.0.1')
  await once(api, 'listening')
  const port = await freePort()
  address = `127.0.0.1:${port}`
  server = spawn(process.execPath, ['--import', 'tsx/esm', 'src/index.ts'], {
    env: {
      ...process.env,
      PORT: String(port),
      CRDT_API_URL: `http://127.0.0.1:${(api.address() as AddressInfo).port}`,
      CRDT_SERVER_TOKEN: SECRET,
      REDIS_URL: 'redis://127.0.0.1:1',
    },
    stdio: 'ignore',
  })
  const alive = (): Promise<boolean> =>
    fetch(`http://${address}/health`).then(
      (r) => r.ok,
      () => false,
    )
  await until(alive, 'the server')
})

after(() => {
  server.kill()
  api.close()
  api.closeAllConnections()
})

beforeEach(() => {
  editors = {}
  stored = {}
  apiFails = false
  slowSave = 0
})

function recording(...who: string[]): string {
  const uuid = randomUUID()
  editors[uuid] = who
  return uuid
}

function documentWith(text: string): Uint8Array {
  const doc = new Y.Doc()
  doc.getText('words').insert(0, text)
  return Y.encodeStateAsUpdate(doc)
}

function store(uuid: string, text: string): void {
  stored[uuid] = Buffer.from(documentWith(text)).toString('base64')
}

function wordsStored(uuid: string): string {
  const doc = new Y.Doc()
  Y.applyUpdate(doc, Buffer.from(stored[uuid] ?? 'AAA=', 'base64'))
  return doc.getText('words').toString()
}

/** One person with the document open. Messages: 0, the kind, a length, the bytes. */
class Person {
  readonly doc = new Y.Doc()
  constructor(readonly ws: WebSocket) {
    ws.on('message', (data: Buffer) => {
      const [channel, kind, size = 0] = data
      assert.ok(size < 128, 'these tests keep documents short')
      if (channel !== 0) return
      if (kind === 0) {
        ws.send(message(1, Y.encodeStateAsUpdate(this.doc, data.subarray(3))))
      } else {
        Y.applyUpdate(this.doc, data.subarray(3), 'server')
      }
    })
    this.doc.on('update', (update: Uint8Array, from: unknown) => {
      if (from !== 'server') ws.send(message(2, update))
    })
    ws.send(message(0, Y.encodeStateVector(this.doc)))
  }
  get words(): string {
    return this.doc.getText('words').toString()
  }
  write(text: string): void {
    this.doc.getText('words').insert(0, text)
  }
  sees(text: string): Promise<void> {
    return until(() => this.words.includes(text), text)
  }
  async leave(): Promise<void> {
    this.ws.close()
    await once(this.ws, 'close')
  }
}

function message(kind: number, bytes: Uint8Array): Uint8Array {
  assert.ok(bytes.length < 128, 'these tests keep documents short')
  return Uint8Array.from([0, kind, bytes.length, ...bytes])
}

/** Knock at the door: 101 is open, any other number is the refusal. */
function knock(path: string, token: string): Promise<{ status: number; ws: WebSocket }> {
  // The name of a public collection was once enough to enter
  const query = new URLSearchParams({ token, groupId: PUBLIC_COLLECTION })
  const ws = new WebSocket(`ws://${address}/${path}?${query}`)
  return new Promise((resolve, reject) => {
    ws.on('open', () => resolve({ status: 101, ws }))
    ws.on('unexpected-response', (_req, res) => {
      resolve({ status: res.statusCode ?? 0, ws })
      ws.terminate()
    })
    ws.on('error', reject)
  })
}

async function answerTo(path: string, token: string): Promise<number> {
  const { status, ws } = await knock(path, token)
  ws.terminate()
  return status
}

async function enter(uuid: string, token: string): Promise<Person> {
  const { status, ws } = await knock(uuid, token)
  assert.equal(status, 101)
  return new Person(ws)
}

test('an outsider who names a public collection does not open a private recording', async () => {
  const uuid = recording('member')
  assert.equal(await answerTo(uuid, 'outsider'), 403)
  assert.equal(await answerTo(uuid, 'member'), 101)
})

test('a recording that does not exist is refused', async () => {
  assert.equal(await answerTo(randomUUID(), 'member'), 403)
})

test('an expired login is refused as such', async () => {
  assert.equal(await answerTo(recording('member'), 'expired'), 401)
})

test('when the API does not answer the question, nobody enters', async () => {
  assert.equal(await answerTo(recording('member'), 'api-is-broken'), 503)
})

test('only the UUID of a recording is a document', async () => {
  const uuid = recording('member')
  for (const path of ['', 'x', `media:${uuid}`, `${uuid}/may-edit`, `..%2f${uuid}`]) {
    assert.equal(await answerTo(path, 'member'), 400, path)
  }
})

test('two spellings of one UUID are one document', async () => {
  const uuid = recording('ana', 'ben')
  const ana = await enter(uuid, 'ana')
  const ben = await enter(uuid.toUpperCase(), 'ben')
  ana.write('rain')
  await ben.sees('rain')
  await ana.leave()
  await ben.leave()
})

test('what people wrote is there for the next person', async () => {
  const uuid = recording('ana', 'ben')
  store(uuid, 'before ')
  const ana = await enter(uuid, 'ana')
  await ana.sees('before')
  ana.write('rain ')
  await ana.leave()
  await until(() => wordsStored(uuid).includes('rain'), 'the save')

  const ben = await enter(uuid, 'ben')
  await ben.sees('rain before')
  await ben.leave()
})

test('who comes back during a save gets what is being saved', async () => {
  const uuid = recording('ana', 'ben')
  const ana = await enter(uuid, 'ana')
  ana.write('rain')
  slowSave = 300
  await ana.leave()
  const ben = await enter(uuid, 'ben')
  await ben.sees('rain')
  await ben.leave()
})

test('a document that could not be loaded never replaces the stored one', async () => {
  const uuid = recording('ana')
  store(uuid, 'before')
  apiFails = true
  const ana = await enter(uuid, 'ana')
  ana.write('rain')
  // The server closes: the client keeps its words, and tries again
  await until(() => ana.ws.readyState === WebSocket.CLOSED, 'the close')
  apiFails = false
  await wait(200)
  assert.equal(wordsStored(uuid), 'before')
})
