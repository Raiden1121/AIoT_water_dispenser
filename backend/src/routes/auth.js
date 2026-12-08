import bcrypt from 'bcryptjs'
import { Router } from 'express'
import {
  clearSessionCookie,
  getPublicUserById,
  serializeUser,
  setSessionCookie,
} from '../middleware/auth.js'

export function createAuthRouter({
  config,
  db,
  requireAuth,
  requireDeviceToken,
  nowFn = () => Date.now(),
}) {
  const router = Router()

  router.post('/login', async (req, res) => {
    res.setHeader('Cache-Control', 'no-store')

    const rawUsername = req.body?.username
    const rawPassword = req.body?.password
    if (
      typeof rawUsername !== 'string' ||
      typeof rawPassword !== 'string' ||
      !rawUsername.trim() ||
      !rawPassword
    ) {
      return res.status(400).json({
        error: 'VALIDATION_ERROR',
        message: '請輸入帳號與密碼',
      })
    }

    const userRow = db.get(
      `SELECT id, username, display_name, password_hash, face_person_id,
              height_cm, weight_kg, daily_goal_ml, created_at, updated_at
       FROM users
       WHERE username = ?`,
      rawUsername.trim(),
    )

    if (!userRow) {
      return res.status(401).json({
        error: 'INVALID_CREDENTIALS',
        message: '帳號或密碼錯誤',
      })
    }

    const passwordMatched = await bcrypt.compare(rawPassword, userRow.password_hash)
    if (!passwordMatched) {
      return res.status(401).json({
        error: 'INVALID_CREDENTIALS',
        message: '帳號或密碼錯誤',
      })
    }

    setSessionCookie(res, userRow.id, config, nowFn())
    return res.status(200).json({
      user: serializeUser(userRow),
    })
  })

  router.post('/logout', (_req, res) => {
    res.setHeader('Cache-Control', 'no-store')
    clearSessionCookie(res)
    return res.status(200).json({ ok: true })
  })

  router.get('/me', requireAuth, (req, res) => {
    return res.status(200).json({ user: req.user })
  })

  /**
   * Reserved endpoint for Raspberry Pi recognition pipeline:
   * Called after YuNet + SFace stably identifies a registered member.
   * Creates a short-lived (default 60s), one-time-use login handoff.
   */
  router.post('/face-handoff', requireDeviceToken, (req, res) => {
    const facePersonId = req.body?.face_person_id
    const confidence = req.body?.confidence

    if (
      !Number.isInteger(facePersonId) ||
      facePersonId <= 0
    ) {
      return res.status(400).json({
        error: 'VALIDATION_ERROR',
        message: 'face_person_id 必須為正整數',
      })
    }

    if (
      confidence !== undefined &&
      confidence !== null &&
      (typeof confidence !== 'number' ||
        !Number.isFinite(confidence) ||
        confidence < 0 ||
        confidence > 1)
    ) {
      return res.status(400).json({
        error: 'VALIDATION_ERROR',
        message: 'confidence 必須為 0 至 1 之間的數值',
      })
    }

    const userRow = db.get(
      'SELECT id, display_name, face_person_id FROM users WHERE face_person_id = ?',
      facePersonId,
    )
    if (!userRow) {
      return res.status(404).json({
        error: 'FACE_PERSON_NOT_BOUND',
        message: `找不到對應 face_person_id=${facePersonId} 的組員帳號`,
      })
    }

    const nowMs = nowFn()
    const createdAt = new Date(nowMs).toISOString()
    const expiresAt = new Date(nowMs + config.faceHandoffTtlSeconds * 1000).toISOString()

    const result = db.run(
      `INSERT INTO face_handoffs (user_id, face_person_id, confidence, created_at, expires_at)
       VALUES (?, ?, ?, ?, ?)`,
      userRow.id,
      userRow.face_person_id,
      confidence ?? null,
      createdAt,
      expiresAt,
    )

    return res.status(201).json({
      handoff_id: Number(result.lastInsertRowid),
      face_person_id: userRow.face_person_id,
      display_name: userRow.display_name,
      expires_at: expiresAt,
      ttl_seconds: config.faceHandoffTtlSeconds,
    })
  })

  /**
   * Queried by the frontend LoginPage to detect whether the dispenser just
   * recognized a team member and is ready for one-click login.
   */
  router.get('/face-status', (_req, res) => {
    res.setHeader('Cache-Control', 'no-store')

    const nowMs = nowFn()
    const nowIso = new Date(nowMs).toISOString()

    const row = db.get(
      `SELECT fh.id AS handoff_id, fh.expires_at, u.display_name
       FROM face_handoffs AS fh
       JOIN users AS u ON u.id = fh.user_id
       WHERE fh.consumed_at IS NULL AND fh.expires_at > ?
       ORDER BY fh.id DESC
       LIMIT 1`,
      nowIso,
    )

    if (!row) {
      return res.status(200).json({ ready: false })
    }

    const remainingSeconds = Math.max(
      1,
      Math.ceil((Date.parse(row.expires_at) - nowMs) / 1000),
    )

    return res.status(200).json({
      ready: true,
      handoff_id: row.handoff_id,
      display_name: row.display_name,
      expires_at: row.expires_at,
      remaining_seconds: remainingSeconds,
    })
  })

  /**
   * Consume a valid, unconsumed face recognition handoff exactly once
   * and issue a standard HttpOnly session cookie for that member.
   */
  router.post('/face-login', (req, res) => {
    res.setHeader('Cache-Control', 'no-store')

    const requestedHandoffId = req.body?.handoff_id
    if (
      requestedHandoffId !== undefined &&
      requestedHandoffId !== null &&
      (!Number.isInteger(requestedHandoffId) || requestedHandoffId <= 0)
    ) {
      return res.status(400).json({
        error: 'VALIDATION_ERROR',
        message: 'handoff_id 必須為正整數',
      })
    }

    const nowMs = nowFn()
    const nowIso = new Date(nowMs).toISOString()

    const candidate =
      requestedHandoffId !== undefined && requestedHandoffId !== null
        ? db.get(
            `SELECT id, user_id
             FROM face_handoffs
             WHERE id = ? AND consumed_at IS NULL AND expires_at > ?`,
            requestedHandoffId,
            nowIso,
          )
        : db.get(
            `SELECT id, user_id
             FROM face_handoffs
             WHERE consumed_at IS NULL AND expires_at > ?
             ORDER BY id DESC
             LIMIT 1`,
            nowIso,
          )

    if (!candidate) {
      return res.status(409).json({
        error: 'FACE_HANDOFF_UNAVAILABLE',
        message: '臉部辨識登入憑證已過期或已使用，請重新辨識',
      })
    }

    const claimResult = db.run(
      `UPDATE face_handoffs
       SET consumed_at = ?
       WHERE id = ? AND consumed_at IS NULL AND expires_at > ?`,
      nowIso,
      candidate.id,
      nowIso,
    )

    if (claimResult.changes !== 1) {
      return res.status(409).json({
        error: 'FACE_HANDOFF_UNAVAILABLE',
        message: '臉部辨識登入憑證已過期或已使用，請重新辨識',
      })
    }

    const user = getPublicUserById(db, candidate.user_id)
    if (!user) {
      return res.status(404).json({
        error: 'USER_NOT_FOUND',
        message: '找不到對應的組員帳號',
      })
    }

    setSessionCookie(res, user.id, config, nowMs)
    return res.status(200).json({ user })
  })

  return router
}
