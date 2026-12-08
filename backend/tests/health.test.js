import { describe, expect, it } from 'vitest'
import { createApp } from '../src/app.js'
import { loadConfig } from '../src/config.js'
import { openDatabase } from '../src/db/index.js'
import { seedDefaultUsers } from '../src/db/seed-data.js'
import { invokeApp } from './helpers/http-test-client.js'

describe('GET /api/health and API error handling', () => {
  it('returns healthy status with DB connectivity and without leaking secrets', async () => {
    const db = openDatabase(':memory:')
    seedDefaultUsers(db, { bcryptRounds: 4 })
    const config = loadConfig({
      DB_PATH: ':memory:',
      SESSION_SECRET: 'super-secret-session-value',
      DEVICE_API_TOKEN: 'device-token-secret',
      AZURE_OPENAI_ENDPOINT: '',
      AZURE_OPENAI_API_KEY: '',
      AZURE_OPENAI_DEPLOYMENT: '',
      AI_FALLBACK_MODE: 'false',
    })

    const app = createApp({ config, db })
    const res = await invokeApp(app, { method: 'GET', url: '/api/health' })

    expect(res.status).toBe(200)
    expect(res.headers['cache-control']).toBe('no-store')
    expect(res.body).toMatchObject({
      status: 'ok',
      service: 'aiot-water-dispenser-backend',
      database: 'connected',
      user_count: 4,
      azure_openai_configured: false,
      ai_fallback_mode: false,
      device_token_configured: true,
    })
    expect(typeof res.body.timestamp_utc).toBe('string')

    const serialized = JSON.stringify(res.body)
    expect(serialized).not.toContain('super-secret-session-value')
    expect(serialized).not.toContain('device-token-secret')

    db.close()
  })

  it('reports azure_openai_configured=true when endpoint, key, and deployment are present without exposing key', async () => {
    const db = openDatabase(':memory:')
    const config = loadConfig({
      DB_PATH: ':memory:',
      AZURE_OPENAI_ENDPOINT: 'https://example.openai.azure.com',
      AZURE_OPENAI_API_KEY: 'do-not-leak-this-azure-key',
      AZURE_OPENAI_DEPLOYMENT: 'gpt-4o-mini',
    })

    const app = createApp({ config, db })
    const res = await invokeApp(app, { method: 'GET', url: '/api/health' })

    expect(res.status).toBe(200)
    expect(res.body.azure_openai_configured).toBe(true)
    expect(JSON.stringify(res.body)).not.toContain('do-not-leak-this-azure-key')

    db.close()
  })

  it('returns 503 degraded status when database ping throws', async () => {
    const brokenDb = {
      ping() {
        throw new Error('SQLITE_CANTOPEN')
      },
      get() {
        throw new Error('SQLITE_CANTOPEN')
      },
    }
    const config = loadConfig({ DB_PATH: ':memory:' })
    const app = createApp({ config, db: brokenDb })

    const res = await invokeApp(app, { method: 'GET', url: '/api/health' })
    expect(res.status).toBe(503)
    expect(res.body.status).toBe('degraded')
    expect(res.body.database).toBe('error')
  })

  it('returns structured JSON 404 for unknown /api routes and 400 for malformed JSON', async () => {
    const db = openDatabase(':memory:')
    const config = loadConfig({ DB_PATH: ':memory:' })
    const app = createApp({ config, db })

    const notFound = await invokeApp(app, { method: 'GET', url: '/api/unknown-endpoint' })
    expect(notFound.status).toBe(404)
    expect(notFound.body.error).toBe('NOT_FOUND')

    const badJson = await invokeApp(app, {
      method: 'POST',
      url: '/api/unknown-endpoint',
      headers: { 'content-type': 'application/json' },
      body: '{invalid-json',
    })
    expect(badJson.status).toBe(400)
    expect(badJson.body.error).toBe('INVALID_JSON')

    db.close()
  })
})
