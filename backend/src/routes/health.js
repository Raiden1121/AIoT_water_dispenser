import { Router } from 'express'
import { isAzureConfigured } from '../config.js'

/**
 * Health check router inspired by Exchangent's /api/health contract:
 * Verifies local SQLite connectivity and whether required env vars are set,
 * without calling external Azure services or exposing any secrets.
 */
export function createHealthRouter({ config, db, frontendDistReady = false }) {
  const router = Router()

  router.get('/health', (_req, res) => {
    res.setHeader('Cache-Control', 'no-store')

    try {
      const dbReady = db.ping()
      const userCount = db.get('SELECT COUNT(*) AS count FROM users')?.count ?? 0

      if (!dbReady) {
        return res.status(503).json({
          status: 'degraded',
          service: 'aiot-water-dispenser-backend',
          database: 'error',
          user_count: 0,
          azure_openai_configured: isAzureConfigured(config),
          ai_fallback_mode: config.aiFallbackMode,
          device_token_configured: Boolean(config.deviceApiToken),
          frontend_dist_ready: Boolean(frontendDistReady),
          timestamp_utc: new Date().toISOString(),
        })
      }

      return res.status(200).json({
        status: 'ok',
        service: 'aiot-water-dispenser-backend',
        database: 'connected',
        user_count: userCount,
        azure_openai_configured: isAzureConfigured(config),
        ai_fallback_mode: config.aiFallbackMode,
        device_token_configured: Boolean(config.deviceApiToken),
        frontend_dist_ready: Boolean(frontendDistReady),
        timestamp_utc: new Date().toISOString(),
      })
    } catch {
      return res.status(503).json({
        status: 'degraded',
        service: 'aiot-water-dispenser-backend',
        database: 'error',
        user_count: 0,
        azure_openai_configured: isAzureConfigured(config),
        ai_fallback_mode: config.aiFallbackMode,
        device_token_configured: Boolean(config.deviceApiToken),
        frontend_dist_ready: Boolean(frontendDistReady),
        timestamp_utc: new Date().toISOString(),
      })
    }
  })

  return router
}
