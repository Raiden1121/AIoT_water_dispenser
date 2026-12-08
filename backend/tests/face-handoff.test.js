import { describe, expect, it } from 'vitest'
import { createApp } from '../src/app.js'
import { loadConfig } from '../src/config.js'
import { openDatabase } from '../src/db/index.js'
import { seedDefaultUsers } from '../src/db/seed-data.js'
import { extractCookieHeader, invokeApp } from './helpers/http-test-client.js'

function setupFaceTestContext(initialNowMs = Date.parse('2026-12-08T05:00:00.000Z')) {
  let nowMs = initialNowMs
  const db = openDatabase(':memory:')
  seedDefaultUsers(db, { bcryptRounds: 4 })
  const config = loadConfig({
    DB_PATH: ':memory:',
    SESSION_SECRET: 'face-test-secret-0123456789abcdef',
    DEVICE_API_TOKEN: 'pi-secret-token',
    FACE_HANDOFF_TTL_SECONDS: '60',
  })
  const app = createApp({ config, db, nowFn: () => nowMs })
  return {
    db,
    app,
    advanceMs(ms) {
      nowMs += ms
    },
  }
}

describe('Reserved Face Recognition Handoff & One-Time Login API', () => {
  it('requires valid X-Device-Token and bound face_person_id for handoff creation', async () => {
    const { app, db } = setupFaceTestContext()
    try {
      const noToken = await invokeApp(app, {
        method: 'POST',
        url: '/api/auth/face-handoff',
        body: { face_person_id: 1 },
      })
      expect(noToken.status).toBe(401)
      expect(noToken.body.error).toBe('INVALID_DEVICE_TOKEN')

      const wrongToken = await invokeApp(app, {
        method: 'POST',
        url: '/api/auth/face-handoff',
        headers: { 'x-device-token': 'wrong-token' },
        body: { face_person_id: 1 },
      })
      expect(wrongToken.status).toBe(401)

      const unboundPerson = await invokeApp(app, {
        method: 'POST',
        url: '/api/auth/face-handoff',
        headers: { 'x-device-token': 'pi-secret-token' },
        body: { face_person_id: 99, confidence: 0.9 },
      })
      expect(unboundPerson.status).toBe(404)
      expect(unboundPerson.body.error).toBe('FACE_PERSON_NOT_BOUND')

      const badConfidence = await invokeApp(app, {
        method: 'POST',
        url: '/api/auth/face-handoff',
        headers: { 'x-device-token': 'pi-secret-token' },
        body: { face_person_id: 1, confidence: 1.5 },
      })
      expect(badConfidence.status).toBe(400)
    } finally {
      db.close()
    }
  })

  it('completes handoff -> status polling -> one-time login and blocks replay', async () => {
    const { app, db, advanceMs } = setupFaceTestContext()
    try {
      const initialStatus = await invokeApp(app, {
        method: 'GET',
        url: '/api/auth/face-status',
      })
      expect(initialStatus.status).toBe(200)
      expect(initialStatus.body).toEqual({ ready: false })

      const handoff = await invokeApp(app, {
        method: 'POST',
        url: '/api/auth/face-handoff',
        headers: { 'x-device-token': 'pi-secret-token' },
        body: { face_person_id: 3, confidence: 0.94 },
      })
      expect(handoff.status).toBe(201)
      expect(handoff.body).toMatchObject({
        face_person_id: 3,
        display_name: '蔡仁懋',
        ttl_seconds: 60,
      })

      advanceMs(15 * 1000)
      const activeStatus = await invokeApp(app, {
        method: 'GET',
        url: '/api/auth/face-status',
      })
      expect(activeStatus.status).toBe(200)
      expect(activeStatus.body).toMatchObject({
        ready: true,
        handoff_id: handoff.body.handoff_id,
        display_name: '蔡仁懋',
        remaining_seconds: 45,
      })
      expect(activeStatus.body.username).toBeUndefined()

      // Claim once -> issues valid HttpOnly cookie for jmtsai
      const faceLogin = await invokeApp(app, {
        method: 'POST',
        url: '/api/auth/face-login',
        body: { handoff_id: handoff.body.handoff_id },
      })
      expect(faceLogin.status).toBe(200)
      expect(faceLogin.body.user.username).toBe('jmtsai')

      const cookie = extractCookieHeader(faceLogin)
      const me = await invokeApp(app, {
        method: 'GET',
        url: '/api/auth/me',
        headers: { cookie },
      })
      expect(me.status).toBe(200)
      expect(me.body.user.display_name).toBe('蔡仁懋')

      // Status is immediately cleared & replay is blocked with 409
      const afterClaimStatus = await invokeApp(app, {
        method: 'GET',
        url: '/api/auth/face-status',
      })
      expect(afterClaimStatus.body).toEqual({ ready: false })

      const replay = await invokeApp(app, {
        method: 'POST',
        url: '/api/auth/face-login',
        body: { handoff_id: handoff.body.handoff_id },
      })
      expect(replay.status).toBe(409)
      expect(replay.body.error).toBe('FACE_HANDOFF_UNAVAILABLE')
    } finally {
      db.close()
    }
  })

  it('expires face handoff strictly after 60 seconds TTL', async () => {
    const { app, db, advanceMs } = setupFaceTestContext()
    try {
      const handoff = await invokeApp(app, {
        method: 'POST',
        url: '/api/auth/face-handoff',
        headers: { 'x-device-token': 'pi-secret-token' },
        body: { face_person_id: 2 },
      })
      expect(handoff.status).toBe(201)

      advanceMs(61 * 1000)

      const expiredStatus = await invokeApp(app, {
        method: 'GET',
        url: '/api/auth/face-status',
      })
      expect(expiredStatus.body).toEqual({ ready: false })

      const expiredLogin = await invokeApp(app, {
        method: 'POST',
        url: '/api/auth/face-login',
        body: { handoff_id: handoff.body.handoff_id },
      })
      expect(expiredLogin.status).toBe(409)
    } finally {
      db.close()
    }
  })
})
