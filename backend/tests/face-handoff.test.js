import { describe, expect, it } from 'vitest'
import { createApp } from '../src/app.js'
import { loadConfig } from '../src/config.js'
import { openDatabase } from '../src/db/index.js'
import { seedDefaultUsers } from '../src/db/seed-data.js'
import { invokeApp } from './helpers/http-test-client.js'

describe('retired global face handoff', () => {
  it('does not expose or allow claims for another browser recognition result', async () => {
    const db = openDatabase(':memory:')
    try {
      seedDefaultUsers(db, { bcryptRounds: 4 })
      const app = createApp({ config: loadConfig({ DB_PATH: ':memory:' }), db })
      expect((await invokeApp(app, { url: '/api/auth/face-status' })).status).toBe(404)
      expect((await invokeApp(app, {
        method: 'POST', url: '/api/auth/face-login', body: { handoff_id: 1 },
      })).status).toBe(404)
      expect((await invokeApp(app, {
        method: 'POST', url: '/api/auth/face-handoff', body: { face_person_id: 1 },
      })).status).toBe(404)
    } finally {
      db.close()
    }
  })
})
