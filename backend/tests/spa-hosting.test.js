import fs from 'node:fs'
import os from 'node:os'
import path from 'node:path'
import { describe, expect, it } from 'vitest'
import { createApp } from '../src/app.js'
import { loadConfig } from '../src/config.js'
import { openDatabase } from '../src/db/index.js'
import {
  DEFAULT_DEV_PASSWORD,
  seedDefaultUsers,
  seedDemoWaterRecords,
} from '../src/db/seed-data.js'
import { extractCookieHeader, invokeApp } from './helpers/http-test-client.js'

const FIXED_NOW_ISO = '2026-12-08T04:00:00.000Z'

function createTempDistDir() {
  const distDir = fs.mkdtempSync(path.join(os.tmpdir(), 'waterdrop-spa-'))
  fs.mkdirSync(path.join(distDir, 'assets'), { recursive: true })
  fs.writeFileSync(
    path.join(distDir, 'index.html'),
    '<!doctype html><html><body><div id="root">WaterDrop SPA</div></body></html>',
    'utf8',
  )
  fs.writeFileSync(
    path.join(distDir, 'assets', 'main-hash.js'),
    'console.log("waterdrop-bundle");',
    'utf8',
  )
  return distDir
}

function setupSpaApp({ distDir, serveFrontend = true } = {}) {
  const nowMs = Date.parse(FIXED_NOW_ISO)
  const db = openDatabase(':memory:')
  seedDefaultUsers(db, { bcryptRounds: 4, nowIso: FIXED_NOW_ISO })
  seedDemoWaterRecords(db, { nowMs })

  const config = loadConfig({
    DB_PATH: ':memory:',
    SESSION_SECRET: 'spa-hosting-test-secret-0123456789abcdef',
    DEVICE_API_TOKEN: 'pi-spa-token',
    AZURE_OPENAI_ENDPOINT: 'https://example-waterdrop.openai.azure.com/',
    AZURE_OPENAI_API_KEY: 'test-key-spa-hosting',
    AZURE_OPENAI_DEPLOYMENT: 'gpt-4.1-mini',
    AI_FALLBACK_MODE: 'false',
    SERVE_FRONTEND: serveFrontend ? 'true' : 'false',
  })

  const aiClientFactory = () => ({
    chat: {
      completions: {
        async create() {
          return {
            choices: [
              {
                message: {
                  content: JSON.stringify({
                    headline: '單一服務環境 AI 分析正常',
                    summary: '前后端同源託管與個人飲水分析流程正常。',
                    goal_explanation: '依體重換算每日建議補水量。',
                    hydration_status: 'on_track',
                    tips: [
                      { title: '定時補水', detail: '每小時喝 200 mL。' },
                      { title: '隨行環保杯', detail: '自備杯減少一次性塑膠瓶。' },
                      { title: '睡前減量', detail: '睡前 2 小時避免過量喝水。' },
                    ],
                  }),
                },
              },
            ],
          }
        },
      },
    },
  })

  const app = createApp({
    config,
    db,
    nowFn: () => nowMs,
    frontendDistDir: distDir,
    aiClientFactory,
  })

  return { app, db }
}

describe('Batch 5A Unified Production Static Hosting & Express 5 SPA Fallback', () => {
  it('serves index.html, immutable hashed assets, SPA route reloads, and keeps /api JSON 404 isolated', async () => {
    const distDir = createTempDistDir()
    const { app, db } = setupSpaApp({ distDir })

    try {
      // 1. Root HTML with no-cache
      const rootRes = await invokeApp(app, { method: 'GET', url: '/' })
      expect(rootRes.status).toBe(200)
      expect(rootRes.headers['content-type']).toContain('text/html')
      expect(rootRes.headers['cache-control']).toBe('no-cache')
      expect(rootRes.text).toContain('WaterDrop SPA')

      // 2. Hashed static bundle asset with immutable cache
      const assetRes = await invokeApp(app, {
        method: 'GET',
        url: '/assets/main-hash.js',
      })
      expect(assetRes.status).toBe(200)
      expect(assetRes.headers['cache-control']).toContain('immutable')
      expect(assetRes.text).toContain('waterdrop-bundle')

      // 3. Reloading any React Router route never 404s
      for (const route of ['/login', '/dashboard', '/ai', '/status', '/nested/path']) {
        const reloadRes = await invokeApp(app, { method: 'GET', url: route })
        expect(reloadRes.status).toBe(200)
        expect(reloadRes.headers['content-type']).toContain('text/html')
        expect(reloadRes.headers['cache-control']).toBe('no-cache')
        expect(reloadRes.text).toContain('WaterDrop SPA')
      }

      // 4. Missing asset returns 404 (not index.html)
      const missingAssetRes = await invokeApp(app, {
        method: 'GET',
        url: '/assets/missing.js',
      })
      expect(missingAssetRes.status).toBe(404)
      expect(missingAssetRes.text).not.toContain('WaterDrop SPA')

      // 5. Unknown API route still returns structured JSON 404
      const unknownApiRes = await invokeApp(app, {
        method: 'GET',
        url: '/api/unknown-route',
      })
      expect(unknownApiRes.status).toBe(404)
      expect(unknownApiRes.body).toMatchObject({ error: 'NOT_FOUND' })
    } finally {
      db.close()
      fs.rmSync(distDir, { recursive: true, force: true })
    }
  })

  it('reports frontend_dist_ready accurately in GET /api/health', async () => {
    const distDir = createTempDistDir()
    const missingDir = path.join(os.tmpdir(), 'waterdrop-nonexistent-dist-dir')

    const enabled = setupSpaApp({ distDir, serveFrontend: true })
    const disabled = setupSpaApp({ distDir, serveFrontend: false })
    const missing = setupSpaApp({ distDir: missingDir, serveFrontend: true })

    try {
      const enabledHealth = await invokeApp(enabled.app, {
        method: 'GET',
        url: '/api/health',
      })
      expect(enabledHealth.status).toBe(200)
      expect(enabledHealth.body.frontend_dist_ready).toBe(true)

      const disabledHealth = await invokeApp(disabled.app, {
        method: 'GET',
        url: '/api/health',
      })
      expect(disabledHealth.status).toBe(200)
      expect(disabledHealth.body.frontend_dist_ready).toBe(false)

      const missingHealth = await invokeApp(missing.app, {
        method: 'GET',
        url: '/api/health',
      })
      expect(missingHealth.status).toBe(200)
      expect(missingHealth.body.frontend_dist_ready).toBe(false)
    } finally {
      enabled.db.close()
      disabled.db.close()
      missing.db.close()
      fs.rmSync(distDir, { recursive: true, force: true })
    }
  })

  it('supports full single-service session workflow across SPA reloads, stats API, and AI API', async () => {
    const distDir = createTempDistDir()
    const { app, db } = setupSpaApp({ distDir })

    try {
      // Load SPA root
      const homeRes = await invokeApp(app, { method: 'GET', url: '/' })
      expect(homeRes.status).toBe(200)

      // Login as demo account on same origin
      const loginRes = await invokeApp(app, {
        method: 'POST',
        url: '/api/auth/login',
        body: { username: 'demo', password: DEFAULT_DEV_PASSWORD },
      })
      expect(loginRes.status).toBe(200)
      const cookie = extractCookieHeader(loginRes)

      // Fetch overview stats
      const statsRes = await invokeApp(app, {
        method: 'GET',
        url: '/api/me/stats/overview',
        headers: { cookie },
      })
      expect(statsRes.status).toBe(200)
      expect(statsRes.body.today.total_ml).toBeGreaterThan(0)

      // Browser hard-reload on /dashboard
      const reloadDash = await invokeApp(app, {
        method: 'GET',
        url: '/dashboard',
        headers: { cookie },
      })
      expect(reloadDash.status).toBe(200)
      expect(reloadDash.text).toContain('WaterDrop SPA')

      // AI analyze call
      const aiRes = await invokeApp(app, {
        method: 'POST',
        url: '/api/me/ai/analyze',
        headers: { cookie },
        body: { days: 7 },
      })
      expect(aiRes.status).toBe(200)
      expect(aiRes.body.analysis.headline).toBe('單一服務環境 AI 分析正常')

      // Browser hard-reload on /ai
      const reloadAi = await invokeApp(app, {
        method: 'GET',
        url: '/ai',
        headers: { cookie },
      })
      expect(reloadAi.status).toBe(200)
      expect(reloadAi.text).toContain('WaterDrop SPA')
    } finally {
      db.close()
      fs.rmSync(distDir, { recursive: true, force: true })
    }
  })
})
