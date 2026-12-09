-- WaterDrop AIoT (小水滴) Node.js Application Database Schema
-- Decoupled from raspberry_pi/recognition private biometric SQLite.

CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL COLLATE NOCASE UNIQUE
        CHECK (length(trim(username)) > 0),
    display_name TEXT NOT NULL
        CHECK (length(trim(display_name)) > 0),
    password_hash TEXT NOT NULL
        CHECK (length(password_hash) > 0),
    face_person_id INTEGER UNIQUE
        CHECK (face_person_id IS NULL OR face_person_id > 0),
    height_cm REAL
        CHECK (height_cm IS NULL OR (height_cm >= 80 AND height_cm <= 250)),
    weight_kg REAL
        CHECK (weight_kg IS NULL OR (weight_kg >= 20 AND weight_kg <= 250)),
    daily_goal_ml INTEGER
        CHECK (daily_goal_ml IS NULL OR (daily_goal_ml >= 500 AND daily_goal_ml <= 6000)),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS water_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT NOT NULL UNIQUE
        CHECK (length(trim(session_id)) > 0),
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    volume_ml REAL NOT NULL
        CHECK (volume_ml >= 0 AND volume_ml <= 10000),
    measurement_status TEXT NOT NULL DEFAULT 'unverified'
        CHECK (measurement_status IN ('estimated', 'confirmed', 'unverified')),
    pulses INTEGER NOT NULL DEFAULT 0
        CHECK (pulses >= 0),
    started_at TEXT NOT NULL,
    ended_at TEXT NOT NULL,
    stop_reason TEXT NOT NULL DEFAULT 'completed'
        CHECK (length(trim(stop_reason)) > 0),
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS face_handoffs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    face_person_id INTEGER NOT NULL
        CHECK (face_person_id > 0),
    confidence REAL
        CHECK (confidence IS NULL OR (confidence >= 0 AND confidence <= 1)),
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    consumed_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_water_records_user_started
    ON water_records(user_id, started_at DESC);

CREATE INDEX IF NOT EXISTS idx_face_handoffs_expires
    ON face_handoffs(expires_at DESC);
