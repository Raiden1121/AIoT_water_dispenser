import path from 'node:path'
import { fileURLToPath } from 'node:url'
import dotenv from 'dotenv'

const __filename = fileURLToPath(import.meta.url)
const __dirname = path.dirname(__filename)

export const BACKEND_ROOT = path.resolve(__dirname, '..')
export const FRONTEND_DIST_DIR = path.resolve(BACKEND_ROOT, '..', 'frontend', 'dist')

dotenv.config({ path: path.join(BACKEND_ROOT, '.env'), quiet: true })

function parsePositiveInt(rawValue, fallback) {
  const parsed = Number.parseInt(String(rawValue ?? ''), 10)
  return Number.isFinite(parsed) && parsed > 0 ? parsed : fallback
}

function parseBool(rawValue, fallback = false) {
  if (rawValue === undefined || rawValue === null || rawValue === '') {
    return fallback
  }
  const normalized = String(rawValue).trim().toLowerCase()
  return normalized === 'true' || normalized === '1' || normalized === 'yes'
}

export function resolveDbPath(rawDbPath) {
  const value = (rawDbPath ?? './data/water_app.sqlite3').trim()
  if (value === ':memory:') {
    return ':memory:'
  }
  return path.isAbsolute(value) ? value : path.resolve(BACKEND_ROOT, value)
}

export function resolveFrontendDistDir(rawDir) {
  const value = String(rawDir ?? '').trim()
  if (!value) {
    return FRONTEND_DIST_DIR
  }
  return path.isAbsolute(value) ? value : path.resolve(BACKEND_ROOT, value)
}

export function loadConfig(env = process.env) {
  const azureEndpoint = (env.AZURE_OPENAI_ENDPOINT ?? '').trim()
  const azureApiKey = (env.AZURE_OPENAI_API_KEY ?? '').trim()
  const azureDeployment = (env.AZURE_OPENAI_DEPLOYMENT ?? '').trim()
  const azureApiVersion = (env.AZURE_OPENAI_API_VERSION ?? '2024-10-21').trim()
  const deviceApiToken = (env.DEVICE_API_TOKEN ?? 'waterdrop-local-device-token').trim()

  return {
    port: parsePositiveInt(env.PORT, 3001),
    host: (env.HOST ?? '0.0.0.0').trim() || '0.0.0.0',
    nodeEnv: (env.NODE_ENV ?? 'development').trim() || 'development',
    dbPath: resolveDbPath(env.DB_PATH),
    sessionSecret:
      (env.SESSION_SECRET ?? 'dev-only-waterdrop-session-secret-change-me').trim(),
    sessionTtlHours: parsePositiveInt(env.SESSION_TTL_HOURS, 168),
    deviceApiToken,
    faceWorkerUrl: (env.FACE_WORKER_URL ?? 'http://127.0.0.1:8765').trim(),
    secureCookies: parseBool(env.SECURE_COOKIES, env.NODE_ENV === 'production'),
    azureOpenAI: {
      endpoint: azureEndpoint,
      apiKey: azureApiKey,
      deployment: azureDeployment,
      apiVersion: azureApiVersion,
    },
    aiFallbackMode: parseBool(env.AI_FALLBACK_MODE, false),
    frontendDistDir: resolveFrontendDistDir(env.FRONTEND_DIST_DIR),
    serveFrontend: parseBool(env.SERVE_FRONTEND, true),
  }
}

export function isAzureConfigured(config) {
  return Boolean(
    config.azureOpenAI.endpoint &&
      config.azureOpenAI.apiKey &&
      config.azureOpenAI.deployment,
  )
}
