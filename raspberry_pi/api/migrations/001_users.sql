CREATE TABLE users (
    id INTEGER PRIMARY KEY,
    username TEXT NOT NULL COLLATE NOCASE UNIQUE
        CHECK (length(trim(username)) > 0),
    display_name TEXT NOT NULL
        CHECK (length(trim(display_name)) > 0),
    password_hash TEXT NOT NULL
        CHECK (length(password_hash) > 0),
    role TEXT NOT NULL DEFAULT 'user'
        CHECK (role IN ('user', 'admin')),
    active INTEGER NOT NULL DEFAULT 1
        CHECK (active IN (0, 1)),
    face_person_id INTEGER UNIQUE
        CHECK (face_person_id IS NULL OR face_person_id > 0)
);
