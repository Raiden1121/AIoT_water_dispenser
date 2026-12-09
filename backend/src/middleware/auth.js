import crypto from 'node:crypto'
import { computeEffectiveDailyGoalMl } from '../db/seed-data.js'

export const SESSION_COOKIE_NAME = 'waterdrop_session'

const USER_PUBLIC_COLUMNS = `
  id, username, display_name, face_person_id,
  height_cm, weight_kg, daily_goal_ml, created_at, updated_at
`

export function serializeUser(row) {
  if (!row) {
    return null
  }
  const hasCustomGoal = Number.isFinite(row.daily_goal_ml) && row.daily_goal_ml >= 500
  const hasWeight = Number.isFinite(row.weight_kg) && row.weight_kg >= 20
  const goalSource = hasCustomGoal
    ? 'custom'
    : hasWeight
      ? 'weight_formula'
      : 'default'

  return {
    id: row.id,
    username: row.username,
    display_name: row.display_name,
    face_person_id: row.face_person_id,
    height_cm: row.height_cm,
    weight_kg: row.weight_kg,
    daily_goal_ml: row.daily_goal_ml,
    effective_daily_goal_ml: computeEffectiveDailyGoalMl(row),
    goal_source: goalSource,
    created_at: row.created_at,
    updated_at: row.updated_at,
  }
}

export function getPublicUserById(db, userId) {
  const row = db.get(`SELECT ${USER_PUBLIC_COLUMNS} FROM users WHERE id = ?`, userId)
  return serializeUser(row)
}

function signPayload(encodedPayload, secret) {
  return crypto
    .createHmac('sha256', secret)
    .update(encodedPayload)
    .digest('base64url')
}

export function createSessionToken(userId, config, nowMs = Date.now()) {
  const expMs = nowMs + config.sessionTtlHours * 3600 * 1000
  const encodedPayload = Buffer.from(
    JSON.stringify({ uid: userId, exp: expMs }),
    'utf8',
  ).toString('base64url')
  const signature = signPayload(encodedPayload, config.sessionSecret)
  return `${encodedPayload}.${signature}`
}

export function verifySessionToken(token, config, nowMs = Date.now()) {
  if (typeof token !== 'string' || !token.includes('.')) {
    return null
  }
  const parts = token.split('.')
  if (parts.length !== 2) {
    return null
  }
  const [encodedPayload, receivedSig] = parts
  if (!encodedPayload || !receivedSig) {
    return null
  }

  const expectedSig = signPayload(encodedPayload, config.sessionSecret)
  const receivedBuf = Buffer.from(receivedSig, 'utf8')
  const expectedBuf = Buffer.from(expectedSig, 'utf8')
  if (
    receivedBuf.length !== expectedBuf.length ||
    !crypto.timingSafeEqual(receivedBuf, expectedBuf)
  ) {
    return null
  }

  try {
    const payload = JSON.parse(Buffer.from(encodedPayload, 'base64url').toString('utf8'))
    if (
      !Number.isInteger(payload?.uid) ||
      payload.uid <= 0 ||
      typeof payload?.exp !== 'number' ||
      payload.exp <= nowMs
    ) {
      return null
    }
    return payload
  } catch {
    return null
  }
}

export function setSessionCookie(res, userId, config, nowMs = Date.now()) {
  const token = createSessionToken(userId, config, nowMs)
  res.cookie(SESSION_COOKIE_NAME, token, {
    httpOnly: true,
    sameSite: 'lax',
    secure: config.secureCookies ?? false,
    path: '/',
    maxAge: config.sessionTtlHours * 3600 * 1000,
  })
  return token
}

export function clearSessionCookie(res, config = {}) {
  res.clearCookie(SESSION_COOKIE_NAME, {
    httpOnly: true,
    sameSite: 'lax',
    secure: config.secureCookies ?? false,
    path: '/',
  })
}

export function createRequireAuth({ config, db, nowFn = () => Date.now() }) {
  return function requireAuth(req, res, next) {
    res.setHeader('Cache-Control', 'no-store')

    const token = req.cookies?.[SESSION_COOKIE_NAME]
    const payload = verifySessionToken(token, config, nowFn())
    if (!payload) {
      return res.status(401).json({
        error: 'UNAUTHORIZED',
        message: '請先登入組員帳號',
      })
    }

    const user = getPublicUserById(db, payload.uid)
    if (!user) {
      clearSessionCookie(res, config)
      return res.status(401).json({
        error: 'UNAUTHORIZED',
        message: '登入工作階段已失效，請重新登入',
      })
    }

    req.user = user
    return next()
  }
}
