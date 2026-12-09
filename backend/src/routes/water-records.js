import { Router } from 'express'

function parseIsoTimestamp(rawValue) {
  if (typeof rawValue !== 'string' || !rawValue.trim()) {
    return null
  }
  const parsedMs = Date.parse(rawValue)
  if (!Number.isFinite(parsedMs)) {
    return null
  }
  return { ms: parsedMs, iso: new Date(parsedMs).toISOString() }
}

function serializeWaterRecord(row) {
  if (!row) {
    return null
  }
  const startedMs = Date.parse(row.started_at)
  const endedMs = Date.parse(row.ended_at)
  const durationSeconds =
    Number.isFinite(startedMs) && Number.isFinite(endedMs)
      ? Math.max(0, Math.round((endedMs - startedMs) / 1000))
      : 0

  return {
    id: row.id,
    session_id: row.session_id,
    user_id: row.user_id,
    volume_ml: row.volume_ml,
    measurement_status: row.measurement_status,
    pulses: row.pulses,
    started_at: row.started_at,
    ended_at: row.ended_at,
    duration_seconds: durationSeconds,
    stop_reason: row.stop_reason,
    created_at: row.created_at,
  }
}

/**
 * Hardware water dispense ingestion endpoint: POST /api/water-records
 * Protected by X-Device-Token; maps face_person_id -> user_id and enforces
 * session_id idempotency so network retries never double-count hydration.
 */
export function createHardwareWaterRouter({
  db,
  requireDeviceToken,
  nowFn = () => Date.now(),
}) {
  const router = Router()

  router.post('/water-records', requireDeviceToken, (req, res) => {
    const body = req.body && typeof req.body === 'object' ? req.body : {}

    const sessionId = typeof body.session_id === 'string' ? body.session_id.trim() : ''
    if (!sessionId || sessionId.length > 128) {
      return res.status(400).json({
        error: 'VALIDATION_ERROR',
        message: 'session_id 必須為 1 至 128 字元之非空字串',
      })
    }

    const hasFaceId = body.face_person_id !== undefined && body.face_person_id !== null
    const hasUserId = body.user_id !== undefined && body.user_id !== null
    if (!hasFaceId && !hasUserId) {
      return res.status(400).json({
        error: 'VALIDATION_ERROR',
        message: '請提供 face_person_id 或 user_id',
      })
    }

    let userRow = null
    if (hasFaceId) {
      if (!Number.isInteger(body.face_person_id) || body.face_person_id <= 0) {
        return res.status(400).json({
          error: 'VALIDATION_ERROR',
          message: 'face_person_id 必須為正整數',
        })
      }
      userRow = db.get(
        'SELECT id, username, display_name FROM users WHERE face_person_id = ?',
        body.face_person_id,
      )
    } else {
      if (!Number.isInteger(body.user_id) || body.user_id <= 0) {
        return res.status(400).json({
          error: 'VALIDATION_ERROR',
          message: 'user_id 必須為正整數',
        })
      }
      userRow = db.get(
        'SELECT id, username, display_name FROM users WHERE id = ?',
        body.user_id,
      )
    }

    if (!userRow) {
      return res.status(404).json({
        error: 'USER_NOT_FOUND',
        message: '找不到對應的組員帳號，無法寫入取水紀錄',
      })
    }

    const volumeMl = body.volume_ml
    if (
      typeof volumeMl !== 'number' ||
      !Number.isFinite(volumeMl) ||
      volumeMl < 0 ||
      volumeMl > 10000
    ) {
      return res.status(400).json({
        error: 'VALIDATION_ERROR',
        message: 'volume_ml 必須為 0 至 10000 之間的有限數值',
      })
    }

    const measurementStatus = body.measurement_status ?? 'unverified'
    if (!['estimated', 'confirmed', 'unverified'].includes(measurementStatus)) {
      return res.status(400).json({
        error: 'VALIDATION_ERROR',
        message: 'measurement_status 必須為 estimated、confirmed 或 unverified',
      })
    }

    const pulses = body.pulses ?? 0
    if (!Number.isInteger(pulses) || pulses < 0) {
      return res.status(400).json({
        error: 'VALIDATION_ERROR',
        message: 'pulses 必須為非負整數',
      })
    }

    const started = parseIsoTimestamp(body.started_at)
    const ended = parseIsoTimestamp(body.ended_at)
    if (!started || !ended) {
      return res.status(400).json({
        error: 'VALIDATION_ERROR',
        message: 'started_at 與 ended_at 必須為合法 ISO-8601 時間格式',
      })
    }
    if (ended.ms < started.ms) {
      return res.status(400).json({
        error: 'VALIDATION_ERROR',
        message: 'ended_at 不可早於 started_at',
      })
    }

    const stopReason =
      body.stop_reason === undefined || body.stop_reason === null
        ? 'completed'
        : typeof body.stop_reason === 'string' && body.stop_reason.trim()
          ? body.stop_reason.trim().slice(0, 64)
          : null

    if (!stopReason) {
      return res.status(400).json({
        error: 'VALIDATION_ERROR',
        message: 'stop_reason 若有提供則不可為空白字串',
      })
    }

    const existing = db.get(
      'SELECT * FROM water_records WHERE session_id = ?',
      sessionId,
    )
    if (existing) {
      const sameUser = existing.user_id === userRow.id
      const sameVolume = Math.abs(Number(existing.volume_ml) - volumeMl) < 0.01
      const sameStatus = existing.measurement_status === measurementStatus
      const sameMeasurement = existing.pulses === pulses
        && existing.started_at === started.iso
        && existing.ended_at === ended.iso
        && existing.stop_reason === stopReason
      if (sameUser && sameVolume && sameStatus && sameMeasurement) {
        return res.status(200).json({
          idempotent: true,
          record: serializeWaterRecord(existing),
        })
      }
      return res.status(409).json({
        error: 'SESSION_CONFLICT',
        message: `session_id=${sessionId} 已存在但取水內容不符`,
      })
    }

    const createdAt = new Date(nowFn()).toISOString()
    const result = db.run(
      `INSERT INTO water_records (
         session_id, user_id, volume_ml, measurement_status, pulses,
         started_at, ended_at, stop_reason, created_at
       )
       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)`,
      sessionId,
      userRow.id,
      Math.round(volumeMl * 10) / 10,
      measurementStatus,
      pulses,
      started.iso,
      ended.iso,
      stopReason,
      createdAt,
    )

    const inserted = db.get(
      'SELECT * FROM water_records WHERE id = ?',
      Number(result.lastInsertRowid),
    )

    return res.status(201).json({
      idempotent: false,
      record: serializeWaterRecord(inserted),
    })
  })

  return router
}

/**
 * Self-scoped water history pagination router: GET /api/me/water-records
 */
export function createUserWaterRecordsRouter({ db, requireAuth }) {
  const router = Router()

  router.get('/water-records', requireAuth, (req, res) => {
    const rawLimit = req.query.limit
    const rawOffset = req.query.offset

    const limit =
      rawLimit === undefined ? 20 : Number.parseInt(String(rawLimit), 10)
    const offset =
      rawOffset === undefined ? 0 : Number.parseInt(String(rawOffset), 10)

    if (!Number.isInteger(limit) || limit < 1 || limit > 100) {
      return res.status(400).json({
        error: 'VALIDATION_ERROR',
        message: 'limit 必須為 1 至 100 之間的整數',
      })
    }
    if (!Number.isInteger(offset) || offset < 0) {
      return res.status(400).json({
        error: 'VALIDATION_ERROR',
        message: 'offset 必須為非負整數',
      })
    }

    const total =
      db.get(
        'SELECT COUNT(*) AS count FROM water_records WHERE user_id = ?',
        req.user.id,
      )?.count ?? 0

    const rows = db.all(
      `SELECT *
       FROM water_records
       WHERE user_id = ?
       ORDER BY started_at DESC, id DESC
       LIMIT ? OFFSET ?`,
      req.user.id,
      limit,
      offset,
    )

    const items = rows.map(serializeWaterRecord)
    return res.status(200).json({
      items,
      total,
      limit,
      offset,
      has_more: offset + items.length < total,
    })
  })

  return router
}
