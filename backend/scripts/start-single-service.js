import fs from 'node:fs'
import path from 'node:path'
import { spawn, spawnSync } from 'node:child_process'
import { fileURLToPath } from 'node:url'

const __filename = fileURLToPath(import.meta.url)
const __dirname = path.dirname(__filename)

const BACKEND_ROOT = path.resolve(__dirname, '..')
const FRONTEND_ROOT = path.resolve(BACKEND_ROOT, '..', 'frontend')
const DIST_INDEX_PATH = path.join(FRONTEND_ROOT, 'dist', 'index.html')

const forceBuild = process.argv.includes('--build')
const needsBuild = forceBuild || !fs.existsSync(DIST_INDEX_PATH)

if (needsBuild) {
  console.log(
    forceBuild
      ? '[single-service] Rebuilding frontend bundle (--build)...'
      : '[single-service] frontend/dist/index.html not found, building frontend...',
  )

  const npmBin = process.platform === 'win32' ? 'npm.cmd' : 'npm'
  const buildResult = spawnSync(npmBin, ['--prefix', FRONTEND_ROOT, 'run', 'build'], {
    stdio: 'inherit',
    shell: process.platform === 'win32',
  })

  if (buildResult.status !== 0) {
    console.error('[single-service] Frontend build failed; aborting server startup.')
    process.exit(buildResult.status ?? 1)
  }
}

console.log('[single-service] Starting unified WaterDrop Node.js server (API + SPA)...')
const serverChild = spawn(process.execPath, [path.join(BACKEND_ROOT, 'src', 'server.js')], {
  cwd: BACKEND_ROOT,
  stdio: 'inherit',
  env: {
    ...process.env,
    NODE_ENV: process.env.NODE_ENV || 'production',
    SERVE_FRONTEND: 'true',
  },
})

function forwardSignal(signal) {
  if (!serverChild.killed) {
    serverChild.kill(signal)
  }
}

process.on('SIGINT', () => forwardSignal('SIGINT'))
process.on('SIGTERM', () => forwardSignal('SIGTERM'))

serverChild.on('exit', (code, signal) => {
  if (signal) {
    process.kill(process.pid, signal)
    return
  }
  process.exit(code ?? 0)
})
