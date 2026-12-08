import { Router } from 'express'
import { getPublicUserById } from '../middleware/auth.js'

function hasOwn(obj, key) {
  return Object.prototype.hasOwnProperty.call(obj, key)
}

function validateFiniteRange(value, min, max, label, { integerOnly = false } = {}) {
  if (value === null) {
    return { ok: true, value: null }
  }
  if (typeof value !== 'number' || !Number.isFinite(value)) {
    return { ok: false, message: `${label}必須為有效數值或 null` }
  }
  if (integerOnly && !Number.isInteger(value)) {
    return { ok: false, message: `${label}必須為整數` }
  }
  if (value < min || value > max) {
    return { ok: false, message: `${label}須介於 ${min} 至 ${max} 之間` }
  }
  return { ok: true, value }
}

/**
 * Strictly self-scoped personal profile router (/api/me/profile).
 * Always operates on req.user.id from the verified HttpOnly session cookie;
 * ignores any user_id / username supplied by the caller.
 */
export function createProfileRouter({ db, requireAuth, nowFn = () => Date.now() }) {
  const router = Router()

  router.patch('/profile', requireAuth, (req, res) => {
    const body = req.body && typeof req.body === 'object' ? req.body : {}
    const updates = []
    const params = []

    if (hasOwn(body, 'height_cm')) {
      const check = validateFiniteRange(body.height_cm, 80, 250, '身高（cm）')
      if (!check.ok) {
        return res.status(400).json({ error: 'VALIDATION_ERROR', message: check.message })
      }
      updates.push('height_cm = ?')
      params.push(check.value)
    }

    if (hasOwn(body, 'weight_kg')) {
      const check = validateFiniteRange(body.weight_kg, 20, 250, '體重（kg）')
      if (!check.ok) {
        return res.status(400).json({ error: 'VALIDATION_ERROR', message: check.message })
      }
      updates.push('weight_kg = ?')
      params.push(check.value)
    }

    if (hasOwn(body, 'daily_goal_ml')) {
      const check = validateFiniteRange(body.daily_goal_ml, 500, 6000, '每日目標飲水量（mL）', {
        integerOnly: true,
      })
      if (!check.ok) {
        return res.status(400).json({ error: 'VALIDATION_ERROR', message: check.message })
      }
      updates.push('daily_goal_ml = ?')
      params.push(check.value)
    }

    if (updates.length === 0) {
      return res.status(400).json({
        error: 'VALIDATION_ERROR',
        message: '請至少提供 height_cm、weight_kg 或 daily_goal_ml 其中一項欄位',
      })
    }

    const updatedAt = new Date(nowFn()).toISOString()
    updates.push('updated_at = ?')
    params.push(updatedAt, req.user.id)

    db.run(`UPDATE users SET ${updates.join(', ')} WHERE id = ?`, ...params)

    const updatedUser = getPublicUserById(db, req.user.id)
    return res.status(200).json({ user: updatedUser })
  })

  return router
}
