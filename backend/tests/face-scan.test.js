import { describe, expect, it, vi } from 'vitest'
import { createApp } from '../src/app.js'
import { loadConfig } from '../src/config.js'
import { openDatabase } from '../src/db/index.js'
import { seedDefaultUsers } from '../src/db/seed-data.js'
import { extractCookieHeader, invokeApp } from './helpers/http-test-client.js'

const jpeg = Buffer.from([0xff, 0xd8, 0xff, 0xd9])

function context(results = []) {
  let now = Date.parse('2026-12-08T05:00:00Z')
  const db = openDatabase(':memory:')
  seedDefaultUsers(db, { bcryptRounds: 4 })
  const recognizeFrame = vi.fn(async () => results.shift() ?? { person_id: null, reason: 'unknown' })
  const config = loadConfig({ NODE_ENV: 'production', SESSION_SECRET: 'test-secret', DB_PATH: ':memory:' })
  const app = createApp({ config, db, nowFn: () => now, recognizeFrame })
  return { db, app, recognizeFrame, advance: (ms) => { now += ms } }
}

async function start(app) {
  const response = await invokeApp(app, { method: 'POST', url: '/api/auth/face-scan/start' })
  expect(response.status).toBe(200)
  return extractCookieHeader(response)
}

async function frame(app, cookie, body = jpeg, contentType = 'image/jpeg') {
  return invokeApp(app, {
    method: 'POST', url: '/api/auth/face-scan/frame',
    headers: { cookie, 'content-type': contentType }, body,
  })
}

describe('browser-bound camera face login', () => {
  it('logs Chris in on the same browser after two consecutive matching frames', async () => {
    const ctx = context([{ person_id: 7 }, { person_id: 7 }])
    try {
      const cookie = await start(ctx.app)
      expect((await frame(ctx.app, cookie)).body.status).toBe('scanning')
      const success = await frame(ctx.app, cookie)
      expect(success.status).toBe(200)
      expect(success.body).toMatchObject({ status: 'authenticated', user: { username: 'cychen', face_person_id: 7 } })
      expect(String(success.headers['set-cookie'])).toContain('Secure')
      const me = await invokeApp(ctx.app, {
        url: '/api/auth/me', headers: { cookie: extractCookieHeader(success) },
      })
      expect(me.body.user.username).toBe('cychen')
      expect((await frame(ctx.app, cookie)).status).toBe(409)
    } finally { ctx.db.close() }
  })

  it('does not let another browser consume the first browser result', async () => {
    const ctx = context([{ person_id: 1 }, { person_id: 1 }])
    try {
      const cookie = await start(ctx.app)
      expect((await frame(ctx.app, '')).status).toBe(409)
      expect((await frame(ctx.app, cookie)).body.status).toBe('scanning')
      expect((await frame(ctx.app, '')).status).toBe(409)
      expect((await frame(ctx.app, cookie)).body.user.username).toBe('rytsai')
      expect(ctx.recognizeFrame).toHaveBeenCalledTimes(2)
    } finally { ctx.db.close() }
  })

  it('resets the streak for unknown and changed identities', async () => {
    const ctx = context([
      { person_id: 1 }, { person_id: null }, { person_id: 1 },
      { person_id: 7 }, { person_id: 7 },
    ])
    try {
      const cookie = await start(ctx.app)
      for (let i = 0; i < 4; i += 1) {
        expect((await frame(ctx.app, cookie)).body.status).toBe('scanning')
      }
      expect((await frame(ctx.app, cookie)).body.user.username).toBe('cychen')
    } finally { ctx.db.close() }
  })

  it('rejects invalid MIME, oversized images, cancelled and expired attempts', async () => {
    const ctx = context()
    try {
      let cookie = await start(ctx.app)
      expect((await frame(ctx.app, cookie, jpeg, 'image/png')).status).toBe(415)
      expect((await frame(ctx.app, cookie, Buffer.alloc(600 * 1024))).status).toBe(413)
      const cancel = await invokeApp(ctx.app, {
        method: 'POST', url: '/api/auth/face-scan/cancel', headers: { cookie },
      })
      expect(cancel.status).toBe(200)
      expect((await frame(ctx.app, cookie)).status).toBe(409)
      cookie = await start(ctx.app)
      ctx.advance(31_000)
      expect((await frame(ctx.app, cookie)).status).toBe(409)
    } finally { ctx.db.close() }
  })

  it('retired globally claimable handoff endpoints cannot issue a session', async () => {
    const ctx = context()
    try {
      expect((await invokeApp(ctx.app, { url: '/api/auth/face-status' })).status).toBe(404)
      expect((await invokeApp(ctx.app, { method: 'POST', url: '/api/auth/face-login', body: { handoff_id: 1 } })).status).toBe(404)
    } finally { ctx.db.close() }
  })

  it('rejects a cross-origin scan and limits repeated starts', async () => {
    const ctx = context()
    try {
      const foreign = await invokeApp(ctx.app, {
        method: 'POST', url: '/api/auth/face-scan/start',
        headers: { origin: 'https://attacker.example', host: '172.20.10.14' },
      })
      expect(foreign.status).toBe(403)
      for (let index = 0; index < 5; index += 1) {
        expect((await invokeApp(ctx.app, { method: 'POST', url: '/api/auth/face-scan/start' })).status).toBe(200)
      }
      expect((await invokeApp(ctx.app, { method: 'POST', url: '/api/auth/face-scan/start' })).status).toBe(429)
    } finally { ctx.db.close() }
  })

  it('counts starts separately for LAN clients forwarded by the loopback proxy', async () => {
    const ctx = context()
    try {
      for (let index = 0; index < 5; index += 1) {
        const result = await invokeApp(ctx.app, {
          method: 'POST', url: '/api/auth/face-scan/start',
          headers: { 'x-forwarded-for': '192.168.1.10' },
        })
        expect(result.status).toBe(200)
      }
      const otherClient = await invokeApp(ctx.app, {
        method: 'POST', url: '/api/auth/face-scan/start',
        headers: { 'x-forwarded-for': '192.168.1.11' },
      })
      expect(otherClient.status).toBe(200)
    } finally { ctx.db.close() }
  })

  it('fails closed when worker is unavailable or a face has no account binding', async () => {
    const ctx = context([{ person_id: 99 }, { person_id: 99 }, { person_id: 7 }, { person_id: 7 }])
    try {
      const cookie = await start(ctx.app)
      expect((await frame(ctx.app, cookie)).body.status).toBe('scanning')
      const unbound = await frame(ctx.app, cookie)
      expect(unbound.body.status).not.toBe('authenticated')
      expect((await frame(ctx.app, cookie)).body.status).toBe('scanning')
      expect((await frame(ctx.app, cookie)).body.user.username).toBe('cychen')
      const unavailable = context()
      try {
        unavailable.recognizeFrame.mockRejectedValueOnce(new Error('offline'))
        const otherCookie = await start(unavailable.app)
        const result = await frame(unavailable.app, otherCookie)
        expect(result.status).toBe(503)
        expect(result.headers['set-cookie']).toBeUndefined()
      } finally { unavailable.db.close() }
    } finally { ctx.db.close() }
  })

  it('cannot log in after cancellation while recognition is in flight', async () => {
    const ctx = context([{ person_id: 7 }])
    try {
      const cookie = await start(ctx.app)
      expect((await frame(ctx.app, cookie)).body.status).toBe('scanning')
      let finishRecognition
      ctx.recognizeFrame.mockImplementationOnce(() => new Promise((resolve) => {
        finishRecognition = resolve
      }))
      const pending = frame(ctx.app, cookie)
      for (let index = 0; index < 10 && !finishRecognition; index += 1) {
        await new Promise((resolve) => setTimeout(resolve, 1))
      }
      expect(finishRecognition).toBeTypeOf('function')
      await invokeApp(ctx.app, {
        method: 'POST', url: '/api/auth/face-scan/cancel', headers: { cookie },
      })
      finishRecognition({ person_id: 7 })
      const result = await pending
      expect(result.status).toBe(409)
      expect(result.headers['set-cookie']).toBeUndefined()
    } finally { ctx.db.close() }
  })
})
