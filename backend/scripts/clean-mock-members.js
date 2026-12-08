import { loadConfig } from '../src/config.js'
import { openDatabase } from '../src/db/index.js'

const config = loadConfig()
const db = openDatabase(config.dbPath)

try {
  const result = db.run(
    "DELETE FROM water_records WHERE session_id LIKE 'mock-7d-%'",
  )
  console.log(
    `[clean] Removed ${result.changes} mock 7-day test records from team member accounts (demo-seed-% and real hardware records preserved).`,
  )
} finally {
  db.close()
}
