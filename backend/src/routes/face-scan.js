import crypto from 'node:crypto'
import express, { Router } from 'express'
import { getPublicUserById, setSessionCookie } from '../middleware/auth.js'

const SCAN_COOKIE = 'waterdrop_face_scan'
const SCAN_TTL_MS = 30_000
const MAX_FRAMES = 15
const MAX_ACTIVE = 64
const MAX_STARTS_PER_MINUTE = 5

export function createFaceScanRouter({ config, db, nowFn, recognizeFrame }) {
  const router = Router()
  const attempts = new Map()
  const startsByIp = new Map()
  const cookieOptions = {
    httpOnly: true,
    sameSite: 'strict',
    secure: config.secureCookies,
    path: '/api/auth/face-scan',
  }

  router.use((req, res, next) => {
    res.setHeader('Cache-Control', 'no-store')
    const origin = req.get('origin')
    if (origin) {
      let host
      try { host = new URL(origin).host } catch { host = null }
      if (host !== req.get('host')) {
        return res.status(403).json({ error: 'INVALID_ORIGIN', message: '來源網站不符' })
      }
    }
    return next()
  })

  function clearScan(res) {
    res.clearCookie(SCAN_COOKIE, cookieOptions)
  }

  function currentAttempt(req) {
    const token = req.cookies?.[SCAN_COOKIE]
    const attempt = token && attempts.get(token)
    if (!attempt || attempt.expiresAt <= nowFn()) {
      if (token) attempts.delete(token)
      return null
    }
    return { token, attempt }
  }

  router.post('/start', (req, res) => {
    const now = nowFn()
    for (const [key, attempt] of attempts) {
      if (attempt.expiresAt <= now) attempts.delete(key)
    }
    if (attempts.size >= MAX_ACTIVE) {
      return res.status(429).json({ error: 'TOO_MANY_SCANS', message: '目前掃描人數過多，請稍後再試' })
    }
    const ip = req.ip ?? 'unknown'
    const recentStarts = (startsByIp.get(ip) ?? []).filter((time) => time > now - 60_000)
    if (recentStarts.length >= MAX_STARTS_PER_MINUTE) {
      return res.status(429).json({ error: 'TOO_MANY_SCANS', message: '嘗試過於頻繁，請稍後再試' })
    }
    recentStarts.push(now)
    startsByIp.set(ip, recentStarts)
    const oldToken = req.cookies?.[SCAN_COOKIE]
    if (oldToken) attempts.delete(oldToken)
    const token = crypto.randomBytes(32).toString('base64url')
    attempts.set(token, { expiresAt: now + SCAN_TTL_MS, frames: 0, streak: 0, personId: null, busy: false })
    res.cookie(SCAN_COOKIE, token, { ...cookieOptions, maxAge: SCAN_TTL_MS })
    return res.status(200).json({ expires_in_seconds: 30 })
  })

  router.post('/cancel', (req, res) => {
    const token = req.cookies?.[SCAN_COOKIE]
    if (token) attempts.delete(token)
    clearScan(res)
    return res.status(200).json({ ok: true })
  })

  router.post('/frame', express.raw({ type: 'image/jpeg', limit: '512kb' }), async (req, res) => {
    const current = currentAttempt(req)
    if (!current) {
      clearScan(res)
      return res.status(409).json({ error: 'SCAN_EXPIRED', message: '辨識已逾時，請重新開始' })
    }
    if (req.get('content-type') !== 'image/jpeg') {
      return res.status(415).json({ error: 'INVALID_IMAGE', message: '請提供 JPEG 影像' })
    }
    if (!Buffer.isBuffer(req.body) || req.body.length < 4) {
      return res.status(400).json({ error: 'INVALID_IMAGE', message: '影像無法讀取' })
    }
    const { token, attempt } = current
    if (attempt.busy || attempt.frames >= MAX_FRAMES) {
      return res.status(429).json({ error: 'SCAN_LIMIT', message: '掃描次數過多，請重新開始' })
    }
    attempt.busy = true
    attempt.frames += 1
    try {
      const result = await recognizeFrame(req.body, config.faceWorkerUrl)
      if (attempts.get(token) !== attempt || attempt.expiresAt <= nowFn()) {
        return res.status(409).json({ error: 'SCAN_EXPIRED', message: '辨識已取消或逾時' })
      }
      const personId = Number.isInteger(result?.person_id) ? result.person_id : null
      if (personId === null) {
        attempt.personId = null
        attempt.streak = 0
        return res.status(200).json({ status: 'scanning' })
      }
      attempt.streak = attempt.personId === personId ? attempt.streak + 1 : 1
      attempt.personId = personId
      if (attempt.streak < 2) {
        return res.status(200).json({ status: 'scanning' })
      }
      const row = db.get('SELECT id FROM users WHERE face_person_id = ?', personId)
      const user = row && getPublicUserById(db, row.id)
      if (!user) {
        attempt.personId = null
        attempt.streak = 0
        return res.status(200).json({ status: 'scanning' })
      }
      attempts.delete(token)
      clearScan(res)
      setSessionCookie(res, user.id, config, nowFn())
      return res.status(200).json({ status: 'authenticated', user })
    } catch {
      return res.status(503).json({ error: 'FACE_WORKER_UNAVAILABLE', message: '臉部辨識暫時無法使用，請改用帳密登入' })
    } finally {
      attempt.busy = false
    }
  })

  return router
}
