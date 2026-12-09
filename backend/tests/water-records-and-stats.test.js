import { describe, expect, it } from 'vitest'
import { createApp } from '../src/app.js'
import { loadConfig } from '../src/config.js'
import { openDatabase } from '../src/db/index.js'
import { DEFAULT_DEV_PASSWORD, seedDefaultUsers } from '../src/db/seed-data.js'
import { extractCookieHeader, invokeApp } from './helpers/http-test-client.js'

function setupContext(fixedNowIso = '2026-12-08T04:00:00.000Z') {
  const nowMs = Date.parse(fixedNowIso)
  const db = openDatabase(':memory:')
  seedDefaultUsers(db, { bcryptRounds: 4 })
  const config = loadConfig({
    DB_PATH: ':memory:',
    SESSION_SECRET: 'stats-test-secret-0123456789abcdef',
    DEVICE_API_TOKEN: 'pi-water-token',
  })
  const app = createApp({ config, db, nowFn: () => nowMs })
  return { db, app, deviceHeaders: { 'x-device-token': 'pi-water-token' } }
}

async function loginAs(app, username) {
  const res = await invokeApp(app, {
    method: 'POST',
    url: '/api/auth/login',
    body: { username, password: DEFAULT_DEV_PASSWORD },
  })
  expect(res.status).toBe(200)
  return extractCookieHeader(res)
}

describe('Hardware water-records ingestion, idempotency, isolation, and Asia/Taipei stats', () => {
  it('validates X-Device-Token and payload boundaries on POST /api/water-records', async () => {
    const { app, db, deviceHeaders } = setupContext()
    try {
      const noAuth = await invokeApp(app, {
        method: 'POST',
        url: '/api/water-records',
        body: {
          session_id: 's-1',
          face_person_id: 1,
          volume_ml: 200,
          started_at: '2026-12-08T01:00:00.000Z',
          ended_at: '2026-12-08T01:00:10.000Z',
        },
      })
      expect(noAuth.status).toBe(401)

      const unbound = await invokeApp(app, {
        method: 'POST',
        url: '/api/water-records',
        headers: deviceHeaders,
        body: {
          session_id: 's-unbound',
          face_person_id: 99,
          volume_ml: 200,
          started_at: '2026-12-08T01:00:00.000Z',
          ended_at: '2026-12-08T01:00:10.000Z',
        },
      })
      expect(unbound.status).toBe(404)

      const reversedTimes = await invokeApp(app, {
        method: 'POST',
        url: '/api/water-records',
        headers: deviceHeaders,
        body: {
          session_id: 's-time',
          face_person_id: 1,
          volume_ml: 200,
          started_at: '2026-12-08T01:05:00.000Z',
          ended_at: '2026-12-08T01:00:00.000Z',
        },
      })
      expect(reversedTimes.status).toBe(400)

      const negVolume = await invokeApp(app, {
        method: 'POST',
        url: '/api/water-records',
        headers: deviceHeaders,
        body: {
          session_id: 's-neg',
          face_person_id: 1,
          volume_ml: -5,
          started_at: '2026-12-08T01:00:00.000Z',
          ended_at: '2026-12-08T01:00:10.000Z',
        },
      })
      expect(negVolume.status).toBe(400)
    } finally {
      db.close()
    }
  })

  it('enforces session_id idempotency on retries and rejects conflicting payloads with 409', async () => {
    const { app, db, deviceHeaders } = setupContext()
    try {
      const payload = {
        session_id: '550e8400-e29b-41d4-a716-446655440000',
        face_person_id: 1,
        volume_ml: 240.5,
        pulses: 1082,
        started_at: '2026-12-08T01:30:00.000Z',
        ended_at: '2026-12-08T01:30:12.000Z',
        stop_reason: 'level_reached',
      }

      const first = await invokeApp(app, {
        method: 'POST',
        url: '/api/water-records',
        headers: deviceHeaders,
        body: payload,
      })
      expect(first.status).toBe(201)
      expect(first.body.idempotent).toBe(false)
      expect(first.body.record.duration_seconds).toBe(12)

      // Exact retry -> 200 idempotent, no duplicate row
      const retry = await invokeApp(app, {
        method: 'POST',
        url: '/api/water-records',
        headers: deviceHeaders,
        body: payload,
      })
      expect(retry.status).toBe(200)
      expect(retry.body.idempotent).toBe(true)
      expect(retry.body.record.id).toBe(first.body.record.id)

      // Conflicting volume for same session_id -> 409 conflict
      const conflict = await invokeApp(app, {
        method: 'POST',
        url: '/api/water-records',
        headers: deviceHeaders,
        body: { ...payload, volume_ml: 500 },
      })
      expect(conflict.status).toBe(409)
      expect(conflict.body.error).toBe('SESSION_CONFLICT')

      const count = db.get('SELECT COUNT(*) AS count FROM water_records').count
      expect(count).toBe(1)
    } finally {
      db.close()
    }
  })

  it('isolates water records across users and supports limit/offset pagination', async () => {
    const { app, db, deviceHeaders } = setupContext()
    try {
      // 3 records for rytsai (face 1), 1 huge record for cychen (face 2)
      const events = [
        { sid: 'u1-1', face: 1, ml: 200, t: '2026-12-08T01:00:00.000Z' },
        { sid: 'u1-2', face: 1, ml: 300, t: '2026-12-08T02:00:00.000Z' },
        { sid: 'u1-3', face: 1, ml: 400, t: '2026-12-08T03:00:00.000Z' },
        { sid: 'u2-1', face: 7, ml: 1500, t: '2026-12-08T03:30:00.000Z' },
      ]
      for (const e of events) {
        const res = await invokeApp(app, {
          method: 'POST',
          url: '/api/water-records',
          headers: deviceHeaders,
          body: {
            session_id: e.sid,
            face_person_id: e.face,
            volume_ml: e.ml,
            started_at: e.t,
            ended_at: e.t,
          },
        })
        expect(res.status).toBe(201)
      }

      const cookieA = await loginAs(app, 'rytsai')
      const page1 = await invokeApp(app, {
        method: 'GET',
        url: '/api/me/water-records?limit=2&offset=0',
        headers: { cookie: cookieA },
      })
      expect(page1.status).toBe(200)
      expect(page1.body.total).toBe(3)
      expect(page1.body.has_more).toBe(true)
      expect(page1.body.items.map((r) => r.session_id)).toEqual(['u1-3', 'u1-2'])

      const page2 = await invokeApp(app, {
        method: 'GET',
        url: '/api/me/water-records?limit=2&offset=2',
        headers: { cookie: cookieA },
      })
      expect(page2.status).toBe(200)
      expect(page2.body.has_more).toBe(false)
      expect(page2.body.items.map((r) => r.session_id)).toEqual(['u1-1'])

      // rytsai's overview must strictly sum 900 mL (excluding cychen's 1500 mL)
      const statsA = await invokeApp(app, {
        method: 'GET',
        url: '/api/me/stats/overview',
        headers: { cookie: cookieA },
      })
      expect(statsA.status).toBe(200)
      expect(statsA.body.today.total_ml).toBe(900)
      expect(statsA.body.today.count).toBe(3)

      // cychen's overview must strictly see only cychen's 1500 mL
      const cookieB = await loginAs(app, 'cychen')
      const statsB = await invokeApp(app, {
        method: 'GET',
        url: '/api/me/stats/overview',
        headers: { cookie: cookieB },
      })
      expect(statsB.status).toBe(200)
      expect(statsB.body.today.total_ml).toBe(1500)
      expect(statsB.body.today.count).toBe(1)
    } finally {
      db.close()
    }
  })

  it('computes exact Asia/Taipei midnight boundaries, 7-day trend, and 4 time-slot shares', async () => {
    // Clock fixed at 2026-12-08 12:00 Asia/Taipei (04:00Z)
    const { app, db, deviceHeaders } = setupContext('2026-12-08T04:00:00.000Z')
    try {
      const records = [
        // 2026-12-06 19:00 Taipei (evening) -> 500 mL
        { sid: 'tz-1', ml: 500, t: '2026-12-06T11:00:00.000Z' },
        // 2026-12-07 23:30 Taipei (YESTERDAY night!) -> 300 mL
        { sid: 'tz-2', ml: 300, t: '2026-12-07T15:30:00.000Z' },
        // 2026-12-08 00:30 Taipei (TODAY night! even though UTC is still Dec 7!) -> 200 mL
        { sid: 'tz-3', ml: 200, t: '2026-12-07T16:30:00.000Z' },
        // 2026-12-08 09:00 Taipei (TODAY morning) -> 1000 mL
        { sid: 'tz-4', ml: 1000, t: '2026-12-08T01:00:00.000Z' },
        // 2026-12-08 11:30 Taipei (TODAY afternoon) -> 1200 mL
        { sid: 'tz-5', ml: 1200, t: '2026-12-08T03:30:00.000Z' },
      ]

      for (const r of records) {
        const res = await invokeApp(app, {
          method: 'POST',
          url: '/api/water-records',
          headers: deviceHeaders,
          body: {
            session_id: r.sid,
            face_person_id: 1,
            volume_ml: r.ml,
            started_at: r.t,
            ended_at: r.t,
          },
        })
        expect(res.status).toBe(201)
      }

      const cookie = await loginAs(app, 'rytsai')
      const res = await invokeApp(app, {
        method: 'GET',
        url: '/api/me/stats/overview?days=7',
        headers: { cookie },
      })

      expect(res.status).toBe(200)
      expect(res.body.timezone).toBe('Asia/Taipei')

      // Today (Dec 8 Taipei) = 200 (00:30) + 1000 (09:00) + 1200 (11:30) = 2400 mL (>= 2244 goal!)
      expect(res.body.today).toMatchObject({
        date: '2026-12-08',
        total_ml: 2400,
        count: 3,
        goal_ml: 2244,
        goal_reached: true,
        remaining_ml: 0,
      })

      expect(res.body.weekly).toHaveLength(7)
      const dec7 = res.body.weekly.find((d) => d.date === '2026-12-07')
      const dec6 = res.body.weekly.find((d) => d.date === '2026-12-06')
      expect(dec7.total_ml).toBe(300)
      expect(dec6.total_ml).toBe(500)

      // Total 7d = 3200 mL -> morning 1000, afternoon 1200, evening 500, night 500
      const slotByKey = Object.fromEntries(res.body.time_slots.map((s) => [s.key, s]))
      expect(slotByKey.morning.total_ml).toBe(1000)
      expect(slotByKey.afternoon.total_ml).toBe(1200)
      expect(slotByKey.evening.total_ml).toBe(500)
      expect(slotByKey.night.total_ml).toBe(500)

      expect(res.body.summary_7d).toMatchObject({
        total_ml: 3200,
        total_count: 5,
        days_met_goal: 1,
        active_days: 3,
        dominant_slot: 'afternoon',
      })
    } finally {
      db.close()
    }
  })
})
