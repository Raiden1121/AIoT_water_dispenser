import fs from 'node:fs'
import path from 'node:path'
import { DatabaseSync } from 'node:sqlite'
import { fileURLToPath } from 'node:url'

const __filename = fileURLToPath(import.meta.url)
const __dirname = path.dirname(__filename)
const SCHEMA_SQL = fs.readFileSync(path.join(__dirname, 'schema.sql'), 'utf8')

function toPlainObject(row) {
  return row ? { ...row } : null
}

/**
 * Open and initialize the SQLite database using Node.js built-in node:sqlite.
 * Zero C++ native addon compilation across Windows & Raspberry Pi 5 (ARM64).
 */
export function openDatabase(dbPath) {
  if (dbPath !== ':memory:') {
    fs.mkdirSync(path.dirname(dbPath), { recursive: true })
  }

  const rawDb = new DatabaseSync(dbPath)
  rawDb.exec('PRAGMA foreign_keys = ON;')
  rawDb.exec('PRAGMA busy_timeout = 3000;')
  if (dbPath !== ':memory:') {
    rawDb.exec('PRAGMA journal_mode = WAL;')
  }
  rawDb.exec(SCHEMA_SQL)
  const columns = rawDb.prepare('PRAGMA table_info(water_records)').all()
  if (!columns.some((column) => column.name === 'measurement_status')) {
    rawDb.exec(`ALTER TABLE water_records ADD COLUMN measurement_status TEXT NOT NULL
      DEFAULT 'unverified' CHECK (measurement_status IN ('estimated', 'confirmed', 'unverified'))`)
  }

  return {
    raw: rawDb,
    path: dbPath,
    get(sql, ...params) {
      return toPlainObject(rawDb.prepare(sql).get(...params))
    },
    all(sql, ...params) {
      return rawDb.prepare(sql).all(...params).map((row) => ({ ...row }))
    },
    run(sql, ...params) {
      return rawDb.prepare(sql).run(...params)
    },
    ping() {
      const row = rawDb.prepare('SELECT 1 AS ok').get()
      return row?.ok === 1
    },
    close() {
      rawDb.close()
    },
  }
}
