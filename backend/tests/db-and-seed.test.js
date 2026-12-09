import fs from 'node:fs'
import os from 'node:os'
import path from 'node:path'
import bcrypt from 'bcryptjs'
import { afterEach, describe, expect, it } from 'vitest'
import { openDatabase } from '../src/db/index.js'
import {
  computeEffectiveDailyGoalMl,
  DEFAULT_DEV_PASSWORD,
  seedDefaultUsers,
  seedDemoWaterRecords,
} from '../src/db/seed-data.js'
import { getUserOverviewStats } from '../src/services/stats-service.js'

const tempDirs = []

function createTempDb() {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'waterdrop-db-test-'))
  tempDirs.push(dir)
  return openDatabase(path.join(dir, 'test.sqlite3'))
}

afterEach(() => {
  while (tempDirs.length > 0) {
    const dir = tempDirs.pop()
    fs.rmSync(dir, { recursive: true, force: true })
  }
})

describe('SQLite schema, constraints, and team member + demo seeding', () => {
  it('seeds the 3 real team members and 1 demo showcase account idempotently without overwriting edits', () => {
    const db = createTempDb()
    try {
      const first = seedDefaultUsers(db, { bcryptRounds: 4 })
      expect(first).toEqual({ inserted: 4, totalUsers: 4 })

      const rytsai = db.get('SELECT * FROM users WHERE username = ?', 'rytsai')
      expect(rytsai.display_name).toBe('蔡瑞陽')
      expect(rytsai.face_person_id).toBe(1)
      expect(db.get('SELECT face_person_id FROM users WHERE username = ?', 'cychen').face_person_id).toBe(7)
      expect(db.get('SELECT face_person_id FROM users WHERE username = ?', 'jmtsai').face_person_id).toBe(3)
      expect(bcrypt.compareSync(DEFAULT_DEV_PASSWORD, rytsai.password_hash)).toBe(true)

      const demo = db.get('SELECT * FROM users WHERE username = ?', 'demo')
      expect(demo.display_name).toBe('展示範例帳號')
      expect(demo.face_person_id).toBeNull()
      expect(bcrypt.compareSync(DEFAULT_DEV_PASSWORD, demo.password_hash)).toBe(true)

      // Customize profile then re-run seed: edits must survive intact
      db.run('UPDATE users SET weight_kg = ?, daily_goal_ml = ? WHERE id = ?', 70, 2400, rytsai.id)
      const second = seedDefaultUsers(db, { bcryptRounds: 4 })
      expect(second).toEqual({ inserted: 0, totalUsers: 4 })

      const afterReseed = db.get('SELECT * FROM users WHERE id = ?', rytsai.id)
      expect(afterReseed.weight_kg).toBe(70)
      expect(afterReseed.daily_goal_ml).toBe(2400)
    } finally {
      db.close()
    }
  })

  it('repairs an existing Chris binding without changing the account or water record owner', () => {
    const db = createTempDb()
    try {
      seedDefaultUsers(db, { bcryptRounds: 4 })
      const chris = db.get('SELECT id, password_hash FROM users WHERE username = ?', 'cychen')
      db.run('UPDATE users SET face_person_id = 2 WHERE id = ?', chris.id)
      const now = new Date().toISOString()
      db.run(
        `INSERT INTO water_records (session_id, user_id, volume_ml, pulses, started_at, ended_at, created_at)
         VALUES (?, ?, ?, ?, ?, ?, ?)`,
        'existing-chris-water', chris.id, 250, 0, now, now, now,
      )
      seedDefaultUsers(db, { bcryptRounds: 4 })
      const updated = db.get('SELECT id, password_hash, face_person_id FROM users WHERE username = ?', 'cychen')
      expect(updated).toEqual({ ...chris, face_person_id: 7 })
      expect(db.get('SELECT user_id FROM water_records WHERE session_id = ?', 'existing-chris-water').user_id).toBe(chris.id)
    } finally {
      db.close()
    }
  })

  it('populates rolling 7-day showcase records strictly for demo without touching real members', () => {
    const db = createTempDb()
    // 2026-12-08 15:00 Asia/Taipei
    const fixedNowMs = Date.parse('2026-12-08T07:00:00.000Z')
    try {
      seedDefaultUsers(db, { bcryptRounds: 4 })

      const first = seedDemoWaterRecords(db, { nowMs: fixedNowMs })
      expect(first.inserted).toBeGreaterThan(15)
      expect(first.totalDemoRecords).toBe(first.inserted)

      // Idempotent on second run
      const second = seedDemoWaterRecords(db, { nowMs: fixedNowMs })
      expect(second.inserted).toBe(0)
      expect(second.totalDemoRecords).toBe(first.totalDemoRecords)

      // Real members stay strictly at 0 records
      const demo = db.get('SELECT * FROM users WHERE username = ?', 'demo')
      const nonDemoCount = db.get(
        'SELECT COUNT(*) AS count FROM water_records WHERE user_id != ?',
        demo.id,
      ).count
      expect(nonDemoCount).toBe(0)

      // No future timestamps relative to fixedNowMs
      const futureRows = db.get(
        'SELECT COUNT(*) AS count FROM water_records WHERE started_at > ?',
        new Date(fixedNowMs).toISOString(),
      ).count
      expect(futureRows).toBe(0)

      // Overview stats cover goal_reached both true/false and all 4 time slots
      const overview = getUserOverviewStats(db, demo, { nowMs: fixedNowMs, days: 7 })
      expect(overview.today.total_ml).toBeGreaterThan(0)
      expect(overview.weekly.some((d) => d.goal_reached)).toBe(true)
      expect(overview.weekly.some((d) => !d.goal_reached)).toBe(true)
      for (const slot of overview.time_slots) {
        expect(slot.total_ml).toBeGreaterThan(0)
      }
    } finally {
      db.close()
    }
  })

  it('enforces schema CHECK constraints, foreign keys, and unique session_id', () => {
    const db = createTempDb()
    try {
      seedDefaultUsers(db, { bcryptRounds: 4 })
      const user = db.get('SELECT id FROM users WHERE username = ?', 'cychen')
      const now = new Date().toISOString()

      // Reject out-of-range height/weight
      expect(() =>
        db.run('UPDATE users SET height_cm = ? WHERE id = ?', 30, user.id),
      ).toThrow()
      expect(() =>
        db.run('UPDATE users SET weight_kg = ? WHERE id = ?', 5, user.id),
      ).toThrow()

      // Reject negative water volume
      expect(() =>
        db.run(
          `INSERT INTO water_records (session_id, user_id, volume_ml, started_at, ended_at, created_at)
           VALUES (?, ?, ?, ?, ?, ?)`,
          'sess-neg',
          user.id,
          -10,
          now,
          now,
          now,
        ),
      ).toThrow()

      // Reject unknown user_id foreign key
      expect(() =>
        db.run(
          `INSERT INTO water_records (session_id, user_id, volume_ml, started_at, ended_at, created_at)
           VALUES (?, ?, ?, ?, ?, ?)`,
          'sess-bad-fk',
          9999,
          200,
          now,
          now,
          now,
        ),
      ).toThrow()

      // Enforce unique session_id for hardware idempotency
      db.run(
        `INSERT INTO water_records (session_id, user_id, volume_ml, started_at, ended_at, created_at)
         VALUES (?, ?, ?, ?, ?, ?)`,
        'sess-unique-1',
        user.id,
        250,
        now,
        now,
        now,
      )
      expect(() =>
        db.run(
          `INSERT INTO water_records (session_id, user_id, volume_ml, started_at, ended_at, created_at)
           VALUES (?, ?, ?, ?, ?, ?)`,
          'sess-unique-1',
          user.id,
          250,
          now,
          now,
          now,
        ),
      ).toThrow()
    } finally {
      db.close()
    }
  })

  it('computes effective daily goal from explicit goal, weight formula, or 2000 mL default', () => {
    expect(computeEffectiveDailyGoalMl({ daily_goal_ml: 2600, weight_kg: 60 })).toBe(2600)
    expect(computeEffectiveDailyGoalMl({ daily_goal_ml: null, weight_kg: 68 })).toBe(2244)
    expect(computeEffectiveDailyGoalMl({ daily_goal_ml: null, weight_kg: null })).toBe(2000)
  })
})
