import { mkdtempSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import path from 'node:path'
import { DatabaseSync } from 'node:sqlite'
import { afterEach, describe, expect, it } from 'vitest'
import { createApp } from '../src/app.js'
import { loadConfig } from '../src/config.js'
import { openDatabase } from '../src/db/index.js'
import { seedDefaultUsers } from '../src/db/seed-data.js'
import { getUserOverviewStats } from '../src/services/stats-service.js'
import { invokeApp } from './helpers/http-test-client.js'

const tempDirs = []
afterEach(() => {
  for (const directory of tempDirs.splice(0)) rmSync(directory, { recursive: true, force: true })
})

describe('water record measurement status', () => {
  it('migrates an existing SQLite database without losing records', () => {
    const directory = mkdtempSync(path.join(tmpdir(), 'water-record-status-'))
    tempDirs.push(directory)
    const dbPath = path.join(directory, 'legacy.sqlite3')
    const legacy = new DatabaseSync(dbPath)
    legacy.exec(`CREATE TABLE water_records (
      id INTEGER PRIMARY KEY, session_id TEXT NOT NULL UNIQUE, user_id INTEGER NOT NULL,
      volume_ml REAL NOT NULL, pulses INTEGER NOT NULL, started_at TEXT NOT NULL,
      ended_at TEXT NOT NULL, stop_reason TEXT NOT NULL, created_at TEXT NOT NULL
    );
    INSERT INTO water_records VALUES (
      1, 'legacy-1', 1, 250, 1000, '2026-12-08T01:00:00Z',
      '2026-12-08T01:00:20Z', 'completed', '2026-12-08T01:00:21Z'
    );`)
    legacy.close()

    const first = openDatabase(dbPath)
    expect(first.get('SELECT session_id, measurement_status FROM water_records WHERE id = 1'))
      .toEqual({ session_id: 'legacy-1', measurement_status: 'unverified' })
    first.close()
    const second = openDatabase(dbPath)
    expect(second.get('SELECT COUNT(*) AS count FROM water_records').count).toBe(1)
    second.close()
  })

  it('persists and returns estimated status through the device API', async () => {
    const db = openDatabase(':memory:')
    seedDefaultUsers(db, { bcryptRounds: 4 })
    const app = createApp({
      config: loadConfig({ DB_PATH: ':memory:', DEVICE_API_TOKEN: 'status-test-token' }),
      db,
    })
    const body = {
      session_id: 'estimated-1', face_person_id: 1, volume_ml: 262.4, pulses: 1210,
      started_at: '2026-12-08T15:45:00Z', ended_at: '2026-12-08T15:45:40Z',
      measurement_status: 'estimated',
    }
    try {
      const headers = { 'x-device-token': 'status-test-token' }
      const first = await invokeApp(app, { method: 'POST', url: '/api/water-records', headers, body })
      expect(first.status).toBe(201)
      expect(first.body.record.measurement_status).toBe('estimated')
      const owner = db.get('SELECT * FROM users WHERE face_person_id = ?', body.face_person_id)
      const stats = getUserOverviewStats(db, owner, {
        nowMs: Date.parse('2026-12-08T15:50:00Z'),
      })
      expect(stats.today.estimated_count).toBe(1)
      expect(stats.summary_7d.estimated_count).toBe(1)
      expect(db.get('SELECT measurement_status FROM water_records WHERE session_id = ?', body.session_id))
        .toEqual({ measurement_status: 'estimated' })
      const repeated = await invokeApp(app, { method: 'POST', url: '/api/water-records', headers, body })
      expect(repeated.status).toBe(200)
      expect(repeated.body.record.measurement_status).toBe('estimated')
      const changedPulseCount = await invokeApp(app, {
        method: 'POST', url: '/api/water-records', headers,
        body: { ...body, pulses: 1211 },
      })
      expect(changedPulseCount.status).toBe(409)
      const invalid = await invokeApp(app, {
        method: 'POST', url: '/api/water-records', headers,
        body: { ...body, session_id: 'bad-status', measurement_status: 'accurate' },
      })
      expect(invalid.status).toBe(400)
    } finally {
      db.close()
    }
  })

  it('assigns Face IDs 1, 3, and 7 to their own accounts', async () => {
    const db = openDatabase(':memory:')
    seedDefaultUsers(db, { bcryptRounds: 4 })
    const app = createApp({
      config: loadConfig({ DB_PATH: ':memory:', DEVICE_API_TOKEN: 'mapping-test-token' }),
      db,
    })
    try {
      for (const [faceId, username] of [[1, 'rytsai'], [3, 'jmtsai'], [7, 'cychen']]) {
        const response = await invokeApp(app, {
          method: 'POST', url: '/api/water-records',
          headers: { 'x-device-token': 'mapping-test-token' },
          body: {
            session_id: `face-${faceId}`, face_person_id: faceId,
            volume_ml: 100, pulses: 426,
            started_at: '2026-12-08T15:45:00Z', ended_at: '2026-12-08T15:45:10Z',
            measurement_status: 'estimated',
          },
        })
        expect(response.status).toBe(201)
        expect(db.get(
          'SELECT u.username FROM water_records r JOIN users u ON u.id = r.user_id WHERE r.session_id = ?',
          `face-${faceId}`,
        )).toEqual({ username })
      }
      expect(db.get('SELECT COUNT(*) AS count FROM water_records').count).toBe(3)
    } finally {
      db.close()
    }
  })
})
