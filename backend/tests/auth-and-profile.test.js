import { describe, expect, it } from 'vitest'
import { createApp } from '../src/app.js'
import { loadConfig } from '../src/config.js'
import { openDatabase } from '../src/db/index.js'
import { DEFAULT_DEV_PASSWORD, seedDefaultUsers } from '../src/db/seed-data.js'
import { extractCookieHeader, invokeApp } from './helpers/http-test-client.js'

function setupTestContext(initialNowMs = Date.parse('2026-12-08T04:00:00.000Z')) {
  let nowMs = initialNowMs
  const db = openDatabase(':memory:')
  seedDefaultUsers(db, { bcryptRounds: 4 })
  const config = loadConfig({
    DB_PATH: ':memory:',
    SESSION_SECRET: 'test-session-secret-0123456789abcdef',
    SESSION_TTL_HOURS: '2',
    DEVICE_API_TOKEN: 'test-device-token',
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

describe('Authentication, cookie session security, and self-scoped profile updates', () => {
  it('logs in case-insensitively with HttpOnly cookie, verifies /me, and logs out cleanly', async () => {
    const { app, db } = setupTestContext()
    try {
      const loginRes = await invokeApp(app, {
        method: 'POST',
        url: '/api/auth/login',
        body: { username: 'RYTSAI', password: DEFAULT_DEV_PASSWORD },
      })

      expect(loginRes.status).toBe(200)
      expect(loginRes.body.user).toMatchObject({
        username: 'rytsai',
        display_name: '蔡瑞陽',
        face_person_id: 1,
        height_cm: 174,
        weight_kg: 68,
        effective_daily_goal_ml: 2244,
        goal_source: 'weight_formula',
      })
      expect(loginRes.body.user.password_hash).toBeUndefined()

      const rawSetCookie = String(loginRes.headers['set-cookie'])
      expect(rawSetCookie).toContain('waterdrop_session=')
      expect(rawSetCookie).toContain('HttpOnly')
      expect(rawSetCookie).toContain('SameSite=Lax')

      const cookie = extractCookieHeader(loginRes)
      const meRes = await invokeApp(app, {
        method: 'GET',
        url: '/api/auth/me',
        headers: { cookie },
      })
      expect(meRes.status).toBe(200)
      expect(meRes.headers['cache-control']).toBe('no-store')
      expect(meRes.body.user.username).toBe('rytsai')

      const logoutRes = await invokeApp(app, {
        method: 'POST',
        url: '/api/auth/logout',
        headers: { cookie },
      })
      expect(logoutRes.status).toBe(200)
      expect(logoutRes.body.ok).toBe(true)
      expect(String(logoutRes.headers['set-cookie'])).toContain('waterdrop_session=;')
    } finally {
      db.close()
    }
  })

  it('rejects bad credentials, missing cookies, tampered cookies, and expired sessions', async () => {
    const { app, db, advanceMs } = setupTestContext()
    try {
      const wrongPass = await invokeApp(app, {
        method: 'POST',
        url: '/api/auth/login',
        body: { username: 'rytsai', password: 'wrong-password' },
      })
      expect(wrongPass.status).toBe(401)
      expect(wrongPass.body.error).toBe('INVALID_CREDENTIALS')

      const unknownUser = await invokeApp(app, {
        method: 'POST',
        url: '/api/auth/login',
        body: { username: 'nobody', password: DEFAULT_DEV_PASSWORD },
      })
      expect(unknownUser.status).toBe(401)
      expect(unknownUser.body.message).toBe(wrongPass.body.message)

      const unauthMe = await invokeApp(app, { method: 'GET', url: '/api/auth/me' })
      expect(unauthMe.status).toBe(401)

      const loginRes = await invokeApp(app, {
        method: 'POST',
        url: '/api/auth/login',
        body: { username: 'cychen', password: DEFAULT_DEV_PASSWORD },
      })
      const cookie = extractCookieHeader(loginRes)

      const tamperedRes = await invokeApp(app, {
        method: 'GET',
        url: '/api/auth/me',
        headers: { cookie: `${cookie}tampered` },
      })
      expect(tamperedRes.status).toBe(401)

      // Advance past 2-hour TTL -> must expire cleanly
      advanceMs(2 * 3600 * 1000 + 1000)
      const expiredRes = await invokeApp(app, {
        method: 'GET',
        url: '/api/auth/me',
        headers: { cookie },
      })
      expect(expiredRes.status).toBe(401)
    } finally {
      db.close()
    }
  })

  it('updates height, weight, and custom daily goal strictly for the logged-in user (cross-user isolated)', async () => {
    const { app, db } = setupTestContext()
    try {
      const loginA = await invokeApp(app, {
        method: 'POST',
        url: '/api/auth/login',
        body: { username: 'rytsai', password: DEFAULT_DEV_PASSWORD },
      })
      const cookieA = extractCookieHeader(loginA)

      // Attempt to pass another user's user_id in body — must be ignored and only update rytsai
      const patchWeight = await invokeApp(app, {
        method: 'PATCH',
        url: '/api/me/profile',
        headers: { cookie: cookieA },
        body: { user_id: 2, height_cm: 175.5, weight_kg: 70 },
      })
      expect(patchWeight.status).toBe(200)
      expect(patchWeight.body.user).toMatchObject({
        username: 'rytsai',
        height_cm: 175.5,
        weight_kg: 70,
        daily_goal_ml: null,
        effective_daily_goal_ml: 2310,
        goal_source: 'weight_formula',
      })

      // Confirm user B (cychen) was NOT modified at all
      const cychenRow = db.get('SELECT height_cm, weight_kg FROM users WHERE username = ?', 'cychen')
      expect(cychenRow).toEqual({ height_cm: 176, weight_kg: 72 })

      // Set explicit custom goal, then clear back to null (auto weight formula)
      const customGoal = await invokeApp(app, {
        method: 'PATCH',
        url: '/api/me/profile',
        headers: { cookie: cookieA },
        body: { daily_goal_ml: 2600 },
      })
      expect(customGoal.status).toBe(200)
      expect(customGoal.body.user.effective_daily_goal_ml).toBe(2600)
      expect(customGoal.body.user.goal_source).toBe('custom')

      const resetGoal = await invokeApp(app, {
        method: 'PATCH',
        url: '/api/me/profile',
        headers: { cookie: cookieA },
        body: { daily_goal_ml: null },
      })
      expect(resetGoal.status).toBe(200)
      expect(resetGoal.body.user.effective_daily_goal_ml).toBe(2310)
      expect(resetGoal.body.user.goal_source).toBe('weight_formula')

      // Boundary validations
      const badHeight = await invokeApp(app, {
        method: 'PATCH',
        url: '/api/me/profile',
        headers: { cookie: cookieA },
        body: { height_cm: 40 },
      })
      expect(badHeight.status).toBe(400)

      const badFloatGoal = await invokeApp(app, {
        method: 'PATCH',
        url: '/api/me/profile',
        headers: { cookie: cookieA },
        body: { daily_goal_ml: 2100.5 },
      })
      expect(badFloatGoal.status).toBe(400)

      const emptyPatch = await invokeApp(app, {
        method: 'PATCH',
        url: '/api/me/profile',
        headers: { cookie: cookieA },
        body: {},
      })
      expect(emptyPatch.status).toBe(400)
    } finally {
      db.close()
    }
  })
})
