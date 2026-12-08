import { loadConfig } from '../src/config.js'
import { openDatabase } from '../src/db/index.js'
import {
  DEFAULT_DEV_PASSWORD,
  seedDefaultUsers,
  seedDemoWaterRecords,
} from '../src/db/seed-data.js'

const config = loadConfig()
const db = openDatabase(config.dbPath)

try {
  const { inserted, totalUsers } = seedDefaultUsers(db)
  const { inserted: demoInserted, totalDemoRecords } = seedDemoWaterRecords(db)
  console.log(
    `[seed] SQLite ready at ${config.dbPath} — newly inserted users: ${inserted}, total users: ${totalUsers}`,
  )
  console.log(
    `[seed] Demo showcase account ('demo') 7-day records — newly inserted: ${demoInserted}, total: ${totalDemoRecords}`,
  )
  console.log(
    `[seed] Accounts: demo (showcase) + rytsai / cychen / jmtsai (dev password: ${DEFAULT_DEV_PASSWORD})`,
  )
} finally {
  db.close()
}
