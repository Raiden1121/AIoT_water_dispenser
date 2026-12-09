import bcrypt from 'bcryptjs'
import { getTaipeiDateKey } from '../services/stats-service.js'

export const DEFAULT_DEV_PASSWORD = 'waterdrop123'

const TAIPEI_OFFSET_MS = 8 * 60 * 60 * 1000
const DAY_MS = 24 * 60 * 60 * 1000

export const DEFAULT_TEAM_MEMBERS = [
  {
    username: 'rytsai',
    display_name: '蔡瑞陽',
    face_person_id: 1,
    height_cm: 174,
    weight_kg: 68,
    daily_goal_ml: null,
  },
  {
    username: 'cychen',
    display_name: '陳俊岳',
    face_person_id: 7,
    height_cm: 176,
    weight_kg: 72,
    daily_goal_ml: null,
  },
  {
    username: 'jmtsai',
    display_name: '蔡仁懋',
    face_person_id: 3,
    height_cm: 171,
    weight_kg: 64,
    daily_goal_ml: null,
  },
]

export const DEMO_ACCOUNT = {
  username: 'demo',
  display_name: '展示範例帳號',
  face_person_id: null,
  height_cm: 170,
  weight_kg: 65,
  daily_goal_ml: null,
}

export const DEFAULT_USERS = [...DEFAULT_TEAM_MEMBERS, DEMO_ACCOUNT]

// Rolling 7-day hydration schedule strictly for the 'demo' showcase user (goal ~2145 mL).
// Includes both goal-met and under-goal days, all 4 time slots, and varied stop reasons.
const DEMO_SCHEDULE_DAYS = [
  [
    { hour: 8, minute: 15, ml: 380, reason: 'level_reached' },
    { hour: 10, minute: 20, ml: 360, reason: 'level_reached' },
    { hour: 13, minute: 30, ml: 420, reason: 'level_reached' },
    { hour: 15, minute: 45, ml: 400, reason: 'level_reached' },
    { hour: 18, minute: 50, ml: 410, reason: 'completed' },
    { hour: 22, minute: 15, ml: 290, reason: 'cup_removed' },
  ],
  [
    { hour: 9, minute: 10, ml: 340, reason: 'level_reached' },
    { hour: 13, minute: 20, ml: 410, reason: 'level_reached' },
    { hour: 16, minute: 5, ml: 380, reason: 'cup_removed' },
    { hour: 19, minute: 30, ml: 390, reason: 'level_reached' },
    { hour: 22, minute: 40, ml: 290, reason: 'completed' },
  ],
  [
    { hour: 7, minute: 55, ml: 360, reason: 'level_reached' },
    { hour: 10, minute: 15, ml: 390, reason: 'level_reached' },
    { hour: 12, minute: 45, ml: 430, reason: 'level_reached' },
    { hour: 15, minute: 20, ml: 410, reason: 'level_reached' },
    { hour: 18, minute: 10, ml: 420, reason: 'level_reached' },
    { hour: 22, minute: 5, ml: 340, reason: 'completed' },
  ],
  [
    { hour: 8, minute: 40, ml: 350, reason: 'level_reached' },
    { hour: 10, minute: 50, ml: 320, reason: 'completed' },
    { hour: 14, minute: 10, ml: 440, reason: 'level_reached' },
    { hour: 17, minute: 45, ml: 460, reason: 'level_reached' },
    { hour: 23, minute: 10, ml: 370, reason: 'cup_removed' },
  ],
  [
    { hour: 8, minute: 5, ml: 400, reason: 'level_reached' },
    { hour: 10, minute: 35, ml: 370, reason: 'level_reached' },
    { hour: 13, minute: 15, ml: 410, reason: 'level_reached' },
    { hour: 16, minute: 10, ml: 390, reason: 'level_reached' },
    { hour: 19, minute: 0, ml: 420, reason: 'level_reached' },
    { hour: 22, minute: 20, ml: 300, reason: 'completed' },
  ],
  [
    { hour: 8, minute: 30, ml: 370, reason: 'level_reached' },
    { hour: 10, minute: 45, ml: 350, reason: 'level_reached' },
    { hour: 13, minute: 40, ml: 420, reason: 'level_reached' },
    { hour: 16, minute: 25, ml: 380, reason: 'cup_removed' },
    { hour: 18, minute: 40, ml: 390, reason: 'level_reached' },
    { hour: 22, minute: 10, ml: 270, reason: 'completed' },
  ],
  // Today (day 0)
  [
    { hour: 0, minute: 15, ml: 210, reason: 'completed' },
    { hour: 7, minute: 30, ml: 360, reason: 'level_reached' },
    { hour: 9, minute: 45, ml: 380, reason: 'level_reached' },
    { hour: 12, minute: 30, ml: 410, reason: 'level_reached' },
    { hour: 15, minute: 10, ml: 390, reason: 'level_reached' },
    { hour: 18, minute: 20, ml: 350, reason: 'cup_removed' },
  ],
]

function taipeiLocalToUtcMs(dateKey, hour, minute) {
  const [year, month, day] = dateKey.split('-').map(Number)
  return Date.UTC(year, month - 1, day, hour, minute, 0) - TAIPEI_OFFSET_MS
}

export function computeEffectiveDailyGoalMl(user) {
  if (Number.isFinite(user?.daily_goal_ml) && user.daily_goal_ml >= 500) {
    return Math.round(user.daily_goal_ml)
  }
  if (Number.isFinite(user?.weight_kg) && user.weight_kg >= 20) {
    return Math.round(user.weight_kg * 33)
  }
  return 2000
}

/**
 * Idempotently seed the 3 real team member accounts and the 1 showcase demo account
 * without overwriting existing passwords or user-customized height/weight profiles.
 * Leaves water_records empty so real members only show real hardware/mock records.
 */
export function seedDefaultUsers(db, { bcryptRounds = 10, nowIso } = {}) {
  const timestamp = nowIso ?? new Date().toISOString()
  const passwordHash = bcrypt.hashSync(DEFAULT_DEV_PASSWORD, bcryptRounds)
  let inserted = 0

  for (const member of DEFAULT_USERS) {
    const result = db.run(
      `INSERT INTO users (
         username, display_name, password_hash, face_person_id,
         height_cm, weight_kg, daily_goal_ml, created_at, updated_at
       )
       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
       ON CONFLICT(username) DO NOTHING`,
      member.username,
      member.display_name,
      passwordHash,
      member.face_person_id,
      member.height_cm,
      member.weight_kg,
      member.daily_goal_ml,
      timestamp,
      timestamp,
    )
    if (result.changes > 0) {
      inserted += 1
    }
  }

  // The original web seed used 2 for Chris, while the read-only face DB uses 7.
  // Existing installations need this correction because ON CONFLICT above keeps old rows.
  db.run(
    `UPDATE users SET face_person_id = 7, updated_at = ?
     WHERE username = 'cychen' AND face_person_id = 2`,
    timestamp,
  )

  const totalUsers = db.get('SELECT COUNT(*) AS count FROM users')?.count ?? 0
  return { inserted, totalUsers }
}

/**
 * Idempotently populate a rolling 7-day hydration dataset strictly for the
 * `demo` showcase account (`face_person_id = NULL`). Never touches the 3 real members.
 */
export function seedDemoWaterRecords(db, { nowMs = Date.now() } = {}) {
  const demoUser = db.get('SELECT id FROM users WHERE username = ?', DEMO_ACCOUNT.username)
  if (!demoUser) {
    return { inserted: 0, totalDemoRecords: 0 }
  }

  const todayKey = getTaipeiDateKey(nowMs)
  const [ty, tm, td] = todayKey.split('-').map(Number)
  const todayNoonUtcMs = Date.UTC(ty, tm - 1, td, 4, 0, 0) // 12:00 Asia/Taipei
  const createdAt = new Date(nowMs).toISOString()

  let inserted = 0
  for (let dayIdx = 0; dayIdx < DEMO_SCHEDULE_DAYS.length; dayIdx += 1) {
    const daysAgo = DEMO_SCHEDULE_DAYS.length - 1 - dayIdx
    const dayKey = getTaipeiDateKey(todayNoonUtcMs - daysAgo * DAY_MS)
    const entries = DEMO_SCHEDULE_DAYS[dayIdx]

    for (let i = 0; i < entries.length; i += 1) {
      const entry = entries[i]
      const startedMs = taipeiLocalToUtcMs(dayKey, entry.hour, entry.minute)
      if (daysAgo === 0 && startedMs > nowMs - 60 * 1000) {
        continue
      }

      const durationSec = Math.max(6, Math.round(entry.ml / 24))
      const endedMs = startedMs + durationSec * 1000
      const sessionId = `demo-seed-${dayKey}-s${i + 1}`

      const result = db.run(
        `INSERT INTO water_records (
           session_id, user_id, volume_ml, pulses,
           started_at, ended_at, stop_reason, created_at
         )
         VALUES (?, ?, ?, ?, ?, ?, ?, ?)
         ON CONFLICT(session_id) DO NOTHING`,
        sessionId,
        demoUser.id,
        entry.ml,
        Math.round(entry.ml * 4.5),
        new Date(startedMs).toISOString(),
        new Date(endedMs).toISOString(),
        entry.reason,
        createdAt,
      )

      if (result.changes > 0) {
        inserted += 1
      }
    }
  }

  const totalDemoRecords =
    db.get('SELECT COUNT(*) AS count FROM water_records WHERE user_id = ?', demoUser.id)
      ?.count ?? 0

  return { inserted, totalDemoRecords }
}
