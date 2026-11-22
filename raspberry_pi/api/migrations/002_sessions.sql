CREATE TABLE dispense_sessions (
    session_id TEXT PRIMARY KEY NOT NULL CHECK (
        length(session_id) = 36
        AND substr(session_id, 9, 1) = '-'
        AND substr(session_id, 14, 1) = '-'
        AND substr(session_id, 19, 1) = '-'
        AND substr(session_id, 24, 1) = '-'
        AND lower(session_id) = session_id
        AND substr(session_id, 1, 8) NOT GLOB '*[^0-9a-f]*'
        AND substr(session_id, 10, 4) NOT GLOB '*[^0-9a-f]*'
        AND substr(session_id, 15, 4) NOT GLOB '*[^0-9a-f]*'
        AND substr(session_id, 20, 4) NOT GLOB '*[^0-9a-f]*'
        AND substr(session_id, 25, 12) NOT GLOB '*[^0-9a-f]*'
    ),
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    started_at_utc TEXT NOT NULL CHECK (
        started_at_utc GLOB
        '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]T[0-9][0-9]:[0-9][0-9]:[0-9][0-9].[0-9][0-9][0-9][0-9][0-9][0-9]Z'
    ),
    ended_at_utc TEXT CHECK (
        ended_at_utc IS NULL OR ended_at_utc GLOB
        '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]T[0-9][0-9]:[0-9][0-9]:[0-9][0-9].[0-9][0-9][0-9][0-9][0-9][0-9]Z'
    ),
    status TEXT NOT NULL CHECK (
        status IN ('running', 'completed', 'interrupted', 'failed')
    ),
    pulses INTEGER NOT NULL DEFAULT 0 CHECK (
        typeof(pulses) = 'integer' AND pulses >= 0
    ),
    volume_ml REAL CHECK (
        volume_ml IS NULL OR (
            typeof(volume_ml) IN ('integer', 'real')
            AND volume_ml >= 0
            AND volume_ml <= 1.7976931348623157e308
        )
    ),
    stop_reason TEXT CHECK (
        stop_reason IS NULL OR length(trim(stop_reason)) > 0
    ),
    CHECK (
        status != 'running'
        OR (ended_at_utc IS NULL AND volume_ml IS NULL)
    )
);

CREATE TABLE fault_events (
    id INTEGER PRIMARY KEY,
    occurred_at_utc TEXT NOT NULL CHECK (
        occurred_at_utc GLOB
        '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]T[0-9][0-9]:[0-9][0-9]:[0-9][0-9].[0-9][0-9][0-9][0-9][0-9][0-9]Z'
    ),
    fault_code TEXT NOT NULL CHECK (
        length(trim(fault_code, char(9) || char(10) || char(11) || char(12) || char(13) || ' ')) > 0
    ),
    session_id TEXT REFERENCES dispense_sessions(session_id) ON DELETE SET NULL,
    summary TEXT NOT NULL CHECK (
        length(trim(summary, char(9) || char(10) || char(11) || char(12) || char(13) || ' ')) > 0
    ),
    resolution_status TEXT NOT NULL DEFAULT 'open' CHECK (
        resolution_status IN ('open', 'resolved')
    ),
    resolved_at_utc TEXT CHECK (
        resolved_at_utc IS NULL OR resolved_at_utc GLOB
        '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]T[0-9][0-9]:[0-9][0-9]:[0-9][0-9].[0-9][0-9][0-9][0-9][0-9][0-9]Z'
    ),
    CHECK (
        (resolution_status = 'open' AND resolved_at_utc IS NULL)
        OR (resolution_status = 'resolved' AND resolved_at_utc IS NOT NULL)
    )
);

CREATE INDEX idx_dispense_sessions_user_started_at
    ON dispense_sessions(user_id, started_at_utc DESC);
CREATE INDEX idx_dispense_sessions_status_started_at
    ON dispense_sessions(status, started_at_utc DESC);
CREATE INDEX idx_fault_events_session_occurred_at
    ON fault_events(session_id, occurred_at_utc DESC);
CREATE INDEX idx_fault_events_resolution_time
    ON fault_events(resolution_status, occurred_at_utc DESC);
