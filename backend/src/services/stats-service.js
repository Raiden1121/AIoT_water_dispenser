import { computeEffectiveDailyGoalMl } from '../db/seed-data.js'

const TAIPEI_TIMEZONE = 'Asia/Taipei'
const TAIPEI_OFFSET_MS = 8 * 60 * 60 * 1000
const DAY_MS = 24 * 60 * 60 * 1000
const WEEKDAY_LABELS_ZH = ['日', '一', '二', '三', '四', '五', '六']

const DATE_FORMATTER = new Intl.DateTimeFormat('en-CA', {
  timeZone: TAIPEI_TIMEZONE,
  year: 'numeric',
  month: '2-digit',
  day: '2-digit',
})

const HOUR_FORMATTER = new Intl.DateTimeFormat('en-US', {
  timeZone: TAIPEI_TIMEZONE,
  hour: '2-digit',
  hour12: false,
})

const TIME_SLOT_DEFINITIONS = [
  { key: 'morning', label: '晨間', range: '05:00–11:00' },
  { key: 'afternoon', label: '午後', range: '11:00–17:00' },
  { key: 'evening', label: '傍晚', range: '17:00–22:00' },
  { key: 'night', label: '夜間', range: '22:00–05:00' },
]

export function getTaipeiDateKey(dateOrMs) {
  return DATE_FORMATTER.format(new Date(dateOrMs))
}

export function getTaipeiHour(dateOrMs) {
  const parsed = Number.parseInt(HOUR_FORMATTER.format(new Date(dateOrMs)), 10)
  return parsed === 24 ? 0 : parsed
}

export function classifyTaipeiTimeSlot(hour) {
  if (hour >= 5 && hour < 11) {
    return 'morning'
  }
  if (hour >= 11 && hour < 17) {
    return 'afternoon'
  }
  if (hour >= 17 && hour < 22) {
    return 'evening'
  }
  return 'night'
}

function taipeiMidnightUtcMs(dateKey) {
  const [year, month, day] = dateKey.split('-').map(Number)
  return Date.UTC(year, month - 1, day, 0, 0, 0) - TAIPEI_OFFSET_MS
}

function formatDayMetadata(dateKey) {
  const [year, month, day] = dateKey.split('-').map(Number)
  const weekdayIndex = new Date(Date.UTC(year, month - 1, day)).getUTCDay()
  return {
    date: dateKey,
    label: `${String(month).padStart(2, '0')}/${String(day).padStart(2, '0')}`,
    weekday: WEEKDAY_LABELS_ZH[weekdayIndex],
  }
}

function roundOneDecimal(value) {
  return Math.round(value * 10) / 10
}

/**
 * Aggregate today's progress, N-day trend (default 7 days), and 4 time-of-day slots
 * for one authenticated user strictly in Asia/Taipei local time.
 */
export function getUserOverviewStats(db, user, { nowMs = Date.now(), days = 7 } = {}) {
  const windowDays = Math.min(30, Math.max(1, Number.parseInt(String(days), 10) || 7))
  const goalMl = computeEffectiveDailyGoalMl(user)

  const todayKey = getTaipeiDateKey(nowMs)
  const todayStartUtcMs = taipeiMidnightUtcMs(todayKey)
  const windowStartUtcMs = todayStartUtcMs - (windowDays - 1) * DAY_MS
  const windowEndUtcMs = todayStartUtcMs + DAY_MS

  const dailyMap = new Map()
  for (let offset = windowDays - 1; offset >= 0; offset -= 1) {
    const dayKey = getTaipeiDateKey(todayStartUtcMs - offset * DAY_MS + 12 * 3600 * 1000)
    const meta = formatDayMetadata(dayKey)
    dailyMap.set(dayKey, {
      ...meta,
      total_ml: 0,
      count: 0,
      estimated_count: 0,
      goal_ml: goalMl,
      goal_reached: false,
    })
  }

  const slotMap = new Map(
    TIME_SLOT_DEFINITIONS.map((def) => [
      def.key,
      { ...def, total_ml: 0, count: 0, share_pct: 0 },
    ]),
  )

  const rows = db.all(
    `SELECT volume_ml, started_at, measurement_status
     FROM water_records
     WHERE user_id = ? AND started_at >= ? AND started_at < ?
     ORDER BY started_at ASC`,
    user.id,
    new Date(windowStartUtcMs).toISOString(),
    new Date(windowEndUtcMs).toISOString(),
  )

  let windowTotalMl = 0
  let windowCount = 0
  let estimatedCount = 0

  for (const row of rows) {
    const startedMs = Date.parse(row.started_at)
    if (!Number.isFinite(startedMs)) {
      continue
    }
    const volume = Number(row.volume_ml) || 0
    const dayKey = getTaipeiDateKey(startedMs)
    const dayBucket = dailyMap.get(dayKey)
    if (dayBucket) {
      dayBucket.total_ml += volume
      dayBucket.count += 1
      if (row.measurement_status === 'estimated') dayBucket.estimated_count += 1
    }

    const slotKey = classifyTaipeiTimeSlot(getTaipeiHour(startedMs))
    const slotBucket = slotMap.get(slotKey)
    if (slotBucket) {
      slotBucket.total_ml += volume
      slotBucket.count += 1
    }

    windowTotalMl += volume
    windowCount += 1
    if (row.measurement_status === 'estimated') estimatedCount += 1
  }

  const weekly = Array.from(dailyMap.values()).map((day) => {
    const totalMl = roundOneDecimal(day.total_ml)
    return {
      ...day,
      total_ml: totalMl,
      goal_reached: totalMl >= goalMl,
    }
  })

  const todayEntry = weekly[weekly.length - 1]
  const todayTotalMl = todayEntry.total_ml
  const completionPct = goalMl > 0 ? Math.round((todayTotalMl / goalMl) * 100) : 0

  let dominantSlot = null
  let maxSlotMl = 0
  const timeSlots = Array.from(slotMap.values()).map((slot) => {
    const totalMl = roundOneDecimal(slot.total_ml)
    const sharePct =
      windowTotalMl > 0 ? Math.round((slot.total_ml / windowTotalMl) * 100) : 0
    if (totalMl > maxSlotMl) {
      maxSlotMl = totalMl
      dominantSlot = slot.key
    }
    return {
      ...slot,
      total_ml: totalMl,
      share_pct: sharePct,
    }
  })

  const daysMetGoal = weekly.filter((d) => d.goal_reached).length
  const activeDays = weekly.filter((d) => d.count > 0).length

  return {
    timezone: TAIPEI_TIMEZONE,
    window_days: windowDays,
    today: {
      date: todayEntry.date,
      total_ml: todayTotalMl,
      count: todayEntry.count,
      estimated_count: todayEntry.estimated_count,
      goal_ml: goalMl,
      completion_pct: completionPct,
      remaining_ml: Math.max(0, Math.round(goalMl - todayTotalMl)),
      goal_reached: todayTotalMl >= goalMl,
    },
    weekly,
    time_slots: timeSlots,
    summary_7d: {
      total_ml: roundOneDecimal(windowTotalMl),
      total_count: windowCount,
      estimated_count: estimatedCount,
      avg_daily_ml: Math.round(windowTotalMl / windowDays),
      avg_per_dispense_ml:
        windowCount > 0 ? Math.round(windowTotalMl / windowCount) : 0,
      days_met_goal: daysMetGoal,
      active_days: activeDays,
      dominant_slot: dominantSlot,
    },
  }
}
