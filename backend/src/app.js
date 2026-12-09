import fs from 'node:fs'
import path from 'node:path'
import cookieParser from 'cookie-parser'
import express from 'express'
import { createRequireAuth } from './middleware/auth.js'
import { createRequireDeviceToken } from './middleware/device-auth.js'
import { createAiRouter } from './routes/ai.js'
import { createAuthRouter } from './routes/auth.js'
import { createFaceScanRouter } from './routes/face-scan.js'
import { recognizeFaceFrame } from './services/face-login-service.js'
import { createHealthRouter } from './routes/health.js'
import { createProfileRouter } from './routes/profile.js'
import { createStatsRouter } from './routes/stats.js'
import {
  createHardwareWaterRouter,
  createUserWaterRecordsRouter,
} from './routes/water-records.js'
import { createAiService } from './services/azure-openai-service.js'

/**
 * Create an Express application instance with injected config, SQLite db,
 * and optional wall-clock / AI client factory overrides for deterministic testing.
 */
export function createApp({
  config,
  db,
  nowFn = () => Date.now(),
  aiService,
  aiClientFactory,
  frontendDistDir,
  recognizeFrame = recognizeFaceFrame,
}) {
  const app = express()

  app.disable('x-powered-by')
  // Only the local Caddy proxy may supply the original LAN client address.
  app.set('trust proxy', 'loopback')
  app.use(express.json({ limit: '128kb' }))
  app.use(cookieParser())

  const resolvedDistDir = frontendDistDir ?? config.frontendDistDir
  const indexHtmlPath = resolvedDistDir ? path.join(resolvedDistDir, 'index.html') : null
  const hasBuiltFrontend = Boolean(
    config.serveFrontend !== false && indexHtmlPath && fs.existsSync(indexHtmlPath),
  )

  app.locals.frontendDistReady = hasBuiltFrontend
  app.locals.frontendDistDir = resolvedDistDir

  const requireAuth = createRequireAuth({ config, db, nowFn })
  const requireDeviceToken = createRequireDeviceToken({ config })
  const resolvedAiService =
    aiService ?? createAiService({ config, clientFactory: aiClientFactory, nowFn })

  app.use('/api', createHealthRouter({ config, db, frontendDistReady: hasBuiltFrontend }))
  app.use(
    '/api/auth',
    createAuthRouter({ config, db, requireAuth, nowFn }),
  )
  app.use('/api/auth/face-scan', createFaceScanRouter({ config, db, nowFn, recognizeFrame }))
  app.use('/api/me', createProfileRouter({ db, requireAuth, nowFn }))
  app.use('/api/me', createUserWaterRecordsRouter({ db, requireAuth }))
  app.use('/api/me', createStatsRouter({ db, requireAuth, nowFn }))
  app.use('/api/me', createAiRouter({ db, requireAuth, aiService: resolvedAiService, nowFn }))
  app.use('/api', createHardwareWaterRouter({ db, requireDeviceToken, nowFn }))

  // JSON 404 for unknown API paths
  app.use('/api', (_req, res) => {
    res.status(404).json({
      error: 'NOT_FOUND',
      message: '找不到對應的 API 端點',
    })
  })

  // Production single-service hosting: serve built React bundle + Express 5 SPA fallback
  if (hasBuiltFrontend) {
    app.use(
      express.static(resolvedDistDir, {
        index: false,
        setHeaders(res, filePath) {
          if (path.basename(filePath) === 'index.html') {
            res.setHeader('Cache-Control', 'no-cache')
          } else if (filePath.includes(`${path.sep}assets${path.sep}`)) {
            res.setHeader('Cache-Control', 'public, max-age=31536000, immutable')
          }
        },
      }),
    )

    app.use((req, res, next) => {
      if (req.method !== 'GET' && req.method !== 'HEAD') {
        return next()
      }
      if (req.path === '/api' || req.path.startsWith('/api/')) {
        return next()
      }
      if (req.path.startsWith('/assets/')) {
        return res.status(404).type('text/plain').send('Asset not found')
      }
      res.setHeader('Cache-Control', 'no-cache')
      return res.sendFile(indexHtmlPath)
    })
  }

  // Centralized safe error handler (never expose internal stack traces or secrets)
  app.use((err, _req, res, _next) => {
    if (err?.type === 'entity.parse.failed') {
      return res.status(400).json({
        error: 'INVALID_JSON',
        message: '請求內文不是合法的 JSON 格式',
      })
    }

    const status = Number.isInteger(err?.status) ? err.status : 500
    return res.status(status).json({
      error: err?.code ?? 'INTERNAL_SERVER_ERROR',
      message: status >= 500 ? '伺服器發生內部錯誤' : (err?.message ?? '請求失敗'),
    })
  })

  return app
}
