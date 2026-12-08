import { Router } from 'express'
import { getUserOverviewStats } from '../services/stats-service.js'

/**
 * Self-scoped hydration statistics router: GET /api/me/stats/overview
 */
export function createStatsRouter({ db, requireAuth, nowFn = () => Date.now() }) {
  const router = Router()

  router.get('/stats/overview', requireAuth, (req, res) => {
    const rawDays = req.query.days
    const days = rawDays === undefined ? 7 : Number.parseInt(String(rawDays), 10)
    if (!Number.isInteger(days) || days < 1 || days > 30) {
      return res.status(400).json({
        error: 'VALIDATION_ERROR',
        message: 'days 必須為 1 至 30 之間的整數',
      })
    }

    const overview = getUserOverviewStats(db, req.user, {
      nowMs: nowFn(),
      days,
    })
    return res.status(200).json(overview)
  })

  return router
}
