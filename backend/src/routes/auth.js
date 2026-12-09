import bcrypt from 'bcryptjs'
import { Router } from 'express'
import {
  clearSessionCookie,
  serializeUser,
  setSessionCookie,
} from '../middleware/auth.js'

export function createAuthRouter({
  config,
  db,
  requireAuth,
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
    clearSessionCookie(res, config)
    return res.status(200).json({ ok: true })
  })

  router.get('/me', requireAuth, (req, res) => {
    return res.status(200).json({ user: req.user })
  })

  return router
}
