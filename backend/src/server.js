import os from 'node:os'
import { isAzureConfigured, loadConfig } from './config.js'
import { createApp } from './app.js'
import { openDatabase } from './db/index.js'
import { seedDefaultUsers, seedDemoWaterRecords } from './db/seed-data.js'

function getLanIpv4Addresses() {
  const interfaces = os.networkInterfaces()
  const addresses = []
  for (const list of Object.values(interfaces)) {
    for (const item of list ?? []) {
      if (item.family === 'IPv4' && !item.internal) {
        addresses.push(item.address)
      }
    }
  }
  return addresses
}

const config = loadConfig()
const db = openDatabase(config.dbPath)
const { totalUsers } = seedDefaultUsers(db)
const { totalDemoRecords } = seedDemoWaterRecords(db)

const app = createApp({ config, db })

const server = app.listen(config.port, config.host, () => {
  const localUrl = `http://localhost:${config.port}`
  console.log(
    `[backend] WaterDrop AIoT backend running (bound to ${config.host}:${config.port})`,
  )
  console.log(`[backend] Health check: ${localUrl}/api/health`)
  console.log(
    `[backend] SQLite: ${config.dbPath} (users: ${totalUsers}, demo records: ${totalDemoRecords}) | Azure OpenAI configured: ${isAzureConfigured(config)}`,
  )

  if (app.locals.frontendDistReady) {
    console.log(
      `[backend] Frontend SPA: serving ${app.locals.frontendDistDir} (single-service mode)`,
    )
    console.log(`[backend] Web UI: ${localUrl}`)
    for (const ip of getLanIpv4Addresses().slice(0, 3)) {
      console.log(`[backend] LAN access (same Wi-Fi): http://${ip}:${config.port}`)
    }
  } else {
    console.log(
      `[backend] Frontend SPA: not built yet at ${app.locals.frontendDistDir} (run "npm run deploy:single" to build & serve)`,
    )
  }
})

function shutdown(signal) {
  console.log(`[backend] Received ${signal}, closing HTTP server and SQLite...`)
  server.close(() => {
    db.close()
    process.exit(0)
  })
}

process.on('SIGINT', () => shutdown('SIGINT'))
process.on('SIGTERM', () => shutdown('SIGTERM'))
