import crypto from 'node:crypto'
import { loadConfig } from '../src/config.js'
import { getTaipeiDateKey } from '../src/services/stats-service.js'

const config = loadConfig()
const BASE_URL = process.env.API_BASE_URL ?? `http://127.0.0.1:${config.port}`
const DEVICE_TOKEN = config.deviceApiToken

const TAIPEI_OFFSET_MS = 8 * 60 * 60 * 1000
const DAY_MS = 24 * 60 * 60 * 1000

// Distinct, realistic 7-day schedules (Taipei local hour, mL, stop_reason) per team member
const MEMBER_PROFILES = [
  {
    facePersonId: 1, // 蔡瑞陽 (goal ~2244 mL, balanced morning + afternoon drinker)
    name: '蔡瑞陽',
    days: [
      [
        { hour: 8, minute: 20, ml: 380, reason: 'level_reached' },
        { hour: 10, minute: 15, ml: 350, reason: 'level_reached' },
        { hour: 13, minute: 10, ml: 420, reason: 'level_reached' },
        { hour: 15, minute: 45, ml: 390, reason: 'level_reached' },
        { hour: 18, minute: 30, ml: 410, reason: 'level_reached' },
        { hour: 21, minute: 10, ml: 320, reason: 'cup_removed' },
      ],
      [
        { hour: 9, minute: 5, ml: 360, reason: 'level_reached' },
        { hour: 11, minute: 50, ml: 400, reason: 'level_reached' },
        { hour: 14, minute: 25, ml: 370, reason: 'level_reached' },
        { hour: 17, minute: 40, ml: 410, reason: 'level_reached' },
        { hour: 20, minute: 20, ml: 340, reason: 'level_reached' },
      ],
      [
        { hour: 8, minute: 40, ml: 420, reason: 'level_reached' },
        { hour: 11, minute: 20, ml: 380, reason: 'level_reached' },
        { hour: 13, minute: 55, ml: 410, reason: 'level_reached' },
        { hour: 16, minute: 10, ml: 400, reason: 'level_reached' },
        { hour: 19, minute: 5, ml: 390, reason: 'level_reached' },
        { hour: 21, minute: 45, ml: 300, reason: 'cup_removed' },
      ],
      [
        { hour: 8, minute: 15, ml: 400, reason: 'level_reached' },
        { hour: 10, minute: 45, ml: 360, reason: 'level_reached' },
        { hour: 13, minute: 30, ml: 430, reason: 'level_reached' },
        { hour: 16, minute: 20, ml: 380, reason: 'level_reached' },
        { hour: 19, minute: 15, ml: 420, reason: 'level_reached' },
        { hour: 21, minute: 30, ml: 310, reason: 'level_reached' },
      ],
      [
        { hour: 9, minute: 30, ml: 350, reason: 'level_reached' },
        { hour: 12, minute: 40, ml: 400, reason: 'level_reached' },
        { hour: 15, minute: 20, ml: 380, reason: 'cup_removed' },
        { hour: 18, minute: 50, ml: 390, reason: 'level_reached' },
        { hour: 21, minute: 10, ml: 320, reason: 'level_reached' },
      ],
      [
        { hour: 8, minute: 10, ml: 410, reason: 'level_reached' },
        { hour: 10, minute: 35, ml: 390, reason: 'level_reached' },
        { hour: 13, minute: 20, ml: 420, reason: 'level_reached' },
        { hour: 16, minute: 5, ml: 410, reason: 'level_reached' },
        { hour: 19, minute: 0, ml: 400, reason: 'level_reached' },
        { hour: 21, minute: 25, ml: 290, reason: 'level_reached' },
      ],
      // Today (index 6)
      [
        { hour: 8, minute: 25, ml: 400, reason: 'level_reached' },
        { hour: 10, minute: 40, ml: 360, reason: 'level_reached' },
        { hour: 13, minute: 15, ml: 420, reason: 'level_reached' },
        { hour: 15, minute: 50, ml: 390, reason: 'level_reached' },
        { hour: 18, minute: 30, ml: 380, reason: 'level_reached' },
      ],
    ],
  },
  {
    facePersonId: 2, // 陳俊岳 (goal ~2376 mL, tends to drink late afternoon/night, slightly under goal)
    name: '陳俊岳',
    days: [
      [
        { hour: 11, minute: 30, ml: 350, reason: 'level_reached' },
        { hour: 16, minute: 10, ml: 420, reason: 'level_reached' },
        { hour: 19, minute: 25, ml: 480, reason: 'level_reached' },
        { hour: 22, minute: 40, ml: 410, reason: 'level_reached' },
      ],
      [
        { hour: 10, minute: 20, ml: 320, reason: 'cup_removed' },
        { hour: 14, minute: 45, ml: 400, reason: 'level_reached' },
        { hour: 18, minute: 30, ml: 460, reason: 'level_reached' },
        { hour: 22, minute: 15, ml: 430, reason: 'level_reached' },
      ],
      [
        { hour: 9, minute: 50, ml: 360, reason: 'level_reached' },
        { hour: 13, minute: 20, ml: 420, reason: 'level_reached' },
        { hour: 17, minute: 15, ml: 450, reason: 'level_reached' },
        { hour: 20, minute: 10, ml: 480, reason: 'level_reached' },
        { hour: 23, minute: 5, ml: 380, reason: 'level_reached' },
      ],
      [
        { hour: 12, minute: 10, ml: 380, reason: 'level_reached' },
        { hour: 16, minute: 35, ml: 410, reason: 'level_reached' },
        { hour: 20, minute: 5, ml: 470, reason: 'level_reached' },
        { hour: 22, minute: 50, ml: 390, reason: 'cup_removed' },
      ],
      [
        { hour: 10, minute: 40, ml: 350, reason: 'level_reached' },
        { hour: 15, minute: 5, ml: 430, reason: 'level_reached' },
        { hour: 18, minute: 45, ml: 460, reason: 'level_reached' },
        { hour: 21, minute: 30, ml: 420, reason: 'level_reached' },
        { hour: 23, minute: 20, ml: 360, reason: 'level_reached' },
      ],
      [
        { hour: 11, minute: 15, ml: 400, reason: 'level_reached' },
        { hour: 14, minute: 30, ml: 420, reason: 'level_reached' },
        { hour: 18, minute: 10, ml: 500, reason: 'level_reached' },
        { hour: 21, minute: 40, ml: 520, reason: 'level_reached' },
        { hour: 23, minute: 10, ml: 440, reason: 'level_reached' },
      ],
      // Today
      [
        { hour: 10, minute: 10, ml: 340, reason: 'level_reached' },
        { hour: 14, minute: 20, ml: 420, reason: 'level_reached' },
        { hour: 18, minute: 15, ml: 460, reason: 'level_reached' },
        { hour: 21, minute: 30, ml: 410, reason: 'level_reached' },
      ],
    ],
  },
  {
    facePersonId: 3, // 蔡仁懋 (goal ~2112 mL, frequent small-cup drinker)
    name: '蔡仁懋',
    days: [
      [
        { hour: 7, minute: 50, ml: 300, reason: 'level_reached' },
        { hour: 9, minute: 40, ml: 280, reason: 'level_reached' },
        { hour: 12, minute: 5, ml: 320, reason: 'level_reached' },
        { hour: 14, minute: 30, ml: 310, reason: 'level_reached' },
        { hour: 16, minute: 50, ml: 300, reason: 'level_reached' },
        { hour: 19, minute: 10, ml: 320, reason: 'level_reached' },
        { hour: 21, minute: 0, ml: 290, reason: 'level_reached' },
      ],
      [
        { hour: 8, minute: 15, ml: 310, reason: 'level_reached' },
        { hour: 10, minute: 30, ml: 290, reason: 'level_reached' },
        { hour: 13, minute: 0, ml: 320, reason: 'level_reached' },
        { hour: 15, minute: 40, ml: 300, reason: 'cup_removed' },
        { hour: 18, minute: 20, ml: 310, reason: 'level_reached' },
        { hour: 20, minute: 45, ml: 280, reason: 'level_reached' },
      ],
      [
        { hour: 7, minute: 45, ml: 320, reason: 'level_reached' },
        { hour: 10, minute: 10, ml: 300, reason: 'level_reached' },
        { hour: 12, minute: 45, ml: 310, reason: 'level_reached' },
        { hour: 15, minute: 15, ml: 330, reason: 'level_reached' },
        { hour: 17, minute: 50, ml: 310, reason: 'level_reached' },
        { hour: 20, minute: 15, ml: 300, reason: 'level_reached' },
        { hour: 21, minute: 50, ml: 270, reason: 'level_reached' },
      ],
      [
        { hour: 8, minute: 30, ml: 300, reason: 'level_reached' },
        { hour: 11, minute: 0, ml: 310, reason: 'level_reached' },
        { hour: 13, minute: 40, ml: 320, reason: 'level_reached' },
        { hour: 16, minute: 25, ml: 300, reason: 'level_reached' },
        { hour: 19, minute: 5, ml: 320, reason: 'level_reached' },
        { hour: 21, minute: 20, ml: 290, reason: 'level_reached' },
      ],
      [
        { hour: 8, minute: 0, ml: 310, reason: 'level_reached' },
        { hour: 10, minute: 20, ml: 300, reason: 'level_reached' },
        { hour: 12, minute: 50, ml: 330, reason: 'level_reached' },
        { hour: 15, minute: 30, ml: 310, reason: 'level_reached' },
        { hour: 18, minute: 10, ml: 320, reason: 'level_reached' },
        { hour: 20, minute: 30, ml: 310, reason: 'level_reached' },
        { hour: 22, minute: 5, ml: 260, reason: 'cup_removed' },
      ],
      [
        { hour: 8, minute: 20, ml: 320, reason: 'level_reached' },
        { hour: 10, minute: 45, ml: 300, reason: 'level_reached' },
        { hour: 13, minute: 15, ml: 310, reason: 'level_reached' },
        { hour: 15, minute: 55, ml: 320, reason: 'level_reached' },
        { hour: 18, minute: 35, ml: 310, reason: 'level_reached' },
        { hour: 21, minute: 10, ml: 300, reason: 'level_reached' },
      ],
      // Today
      [
        { hour: 8, minute: 10, ml: 310, reason: 'level_reached' },
        { hour: 10, minute: 25, ml: 300, reason: 'level_reached' },
        { hour: 13, minute: 5, ml: 320, reason: 'level_reached' },
        { hour: 15, minute: 45, ml: 310, reason: 'level_reached' },
      ],
    ],
  },
]

function taipeiLocalToUtcMs(dateKey, hour, minute) {
  const [year, month, day] = dateKey.split('-').map(Number)
  return Date.UTC(year, month - 1, day, hour, minute, 0) - TAIPEI_OFFSET_MS
}

async function postJson(endpoint, payload) {
  const response = await fetch(`${BASE_URL}${endpoint}`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      'X-Device-Token': DEVICE_TOKEN,
    },
    body: JSON.stringify(payload),
  })
  const data = await response.json()
  if (!response.ok) {
    throw new Error(`HTTP ${response.status} ${endpoint}: ${JSON.stringify(data)}`)
  }
  return data
}

async function runSeed7Days() {
  const nowMs = Date.now()
  const todayKey = getTaipeiDateKey(nowMs)
  const [ty, tm, td] = todayKey.split('-').map(Number)
  const todayNoonUtcMs = Date.UTC(ty, tm - 1, td, 4, 0, 0) // 12:00 Taipei

  let created = 0
  let skippedIdempotent = 0

  for (const profile of MEMBER_PROFILES) {
    for (let dayIdx = 0; dayIdx < profile.days.length; dayIdx += 1) {
      const daysAgo = profile.days.length - 1 - dayIdx
      const dayKey = getTaipeiDateKey(todayNoonUtcMs - daysAgo * DAY_MS)
      const entries = profile.days[dayIdx]

      for (let i = 0; i < entries.length; i += 1) {
        const entry = entries[i]
        let startedMs = taipeiLocalToUtcMs(dayKey, entry.hour, entry.minute)
        // Never seed future timestamps on today's date
        if (daysAgo === 0 && startedMs > nowMs - 60 * 1000) {
          continue
        }
        const durationSec = Math.max(6, Math.round(entry.ml / 24))
        const endedMs = startedMs + durationSec * 1000
        const sessionId = `mock-7d-u${profile.facePersonId}-${dayKey}-s${i + 1}`

        const res = await postJson('/api/water-records', {
          session_id: sessionId,
          face_person_id: profile.facePersonId,
          volume_ml: entry.ml,
          pulses: Math.round(entry.ml * 4.5),
          started_at: new Date(startedMs).toISOString(),
          ended_at: new Date(endedMs).toISOString(),
          stop_reason: entry.reason,
        })

        if (res.idempotent) {
          skippedIdempotent += 1
        } else {
          created += 1
        }
      }
    }
  }

  console.log(
    `[mock] 7-day hydration seed complete -> created: ${created}, already existed (idempotent): ${skippedIdempotent}`,
  )
}

async function runSingleDispense(facePersonId, volumeMl) {
  const endedMs = Date.now()
  const durationSec = Math.max(5, Math.round(volumeMl / 24))
  const startedMs = endedMs - durationSec * 1000
  const sessionId = crypto.randomUUID()

  const res = await postJson('/api/water-records', {
    session_id: sessionId,
    face_person_id: facePersonId,
    volume_ml: volumeMl,
    pulses: Math.round(volumeMl * 4.5),
    started_at: new Date(startedMs).toISOString(),
    ended_at: new Date(endedMs).toISOString(),
    stop_reason: 'level_reached',
  })

  console.log(
    `[mock] Pushed live dispense -> face_person_id=${facePersonId}, volume=${volumeMl} mL, session_id=${res.record.session_id}`,
  )
}

async function runFaceHandoff(facePersonId) {
  const res = await postJson('/api/auth/face-handoff', {
    face_person_id: facePersonId,
    confidence: 0.93,
  })
  console.log(
    `[mock] Face handoff ready -> ${res.display_name} (handoff_id=${res.handoff_id}, valid for ${res.ttl_seconds}s)`,
  )
}

function getArgValue(args, flag, fallback) {
  const idx = args.indexOf(flag)
  if (idx === -1 || idx + 1 >= args.length) {
    return fallback
  }
  return args[idx + 1]
}

async function main() {
  const args = process.argv.slice(2)

  if (args.includes('--seed-7days')) {
    await runSeed7Days()
    return
  }

  if (args.includes('--face-handoff')) {
    const faceId = Number.parseInt(getArgValue(args, '--face-handoff', '1'), 10)
    await runFaceHandoff(faceId)
    return
  }

  // Default / --single mode
  const faceId = Number.parseInt(getArgValue(args, '--face', '1'), 10)
  const ml = Number.parseFloat(getArgValue(args, '--ml', '250'))
  await runSingleDispense(faceId, ml)
}

main().catch((error) => {
  console.error('[mock] Failed:', error.message)
  console.error(`[mock] Make sure backend server is running at ${BASE_URL}`)
  process.exit(1)
})
