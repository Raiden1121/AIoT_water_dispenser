"""Application SQLite connection and transactional schema migrations."""
from __future__ import annotations

from pathlib import Path
import sqlite3


CURRENT_SCHEMA_VERSION = 2
DEFAULT_APP_DB_PATH = Path(__file__).resolve().parents[2] / "data" / "water_dispenser.sqlite3"
MIGRATIONS_DIR = Path(__file__).resolve().parent / "migrations"
_MIGRATIONS = ((1, "001_users.sql"), (2, "002_sessions.sql"))


class UnsupportedDatabaseVersionError(RuntimeError):
    """Raised when an application database version cannot be opened by this code."""


def _execute_script_in_transaction(connection: sqlite3.Connection, script: str) -> None:
    """Execute a normal SQL migration script without leaving the active transaction."""
    pending = ""
    for line in script.splitlines(keepends=True):
        pending += line
        if sqlite3.complete_statement(pending):
            if pending.strip():
                connection.execute(pending)
            pending = ""

    if pending.strip():
        raise sqlite3.OperationalError("migration contains an incomplete SQL statement")


def _apply_migrations(connection: sqlite3.Connection) -> None:
    version = int(connection.execute("PRAGMA user_version").fetchone()[0])
    if version > CURRENT_SCHEMA_VERSION:
        raise UnsupportedDatabaseVersionError(
            f"應用資料庫版本 {version} 高於程式支援版本 {CURRENT_SCHEMA_VERSION}；拒絕降版開啟。"
        )
    if version < 0:
        raise UnsupportedDatabaseVersionError(f"應用資料庫版本無效：{version}。")

    for migration_version, migration_name in _MIGRATIONS:
        if version >= migration_version:
            continue
        migration_path = MIGRATIONS_DIR / migration_name
        try:
            migration_sql = migration_path.read_text(encoding="utf-8")
        except OSError as exc:
            raise RuntimeError(f"無法讀取資料庫 migration：{migration_path}") from exc
        _execute_script_in_transaction(connection, migration_sql)
        connection.execute(f"PRAGMA user_version = {migration_version}")
        version = migration_version

    if version != CURRENT_SCHEMA_VERSION:
        raise UnsupportedDatabaseVersionError(
            f"應用資料庫版本 {version} 尚無對應 migration。"
        )

    users_table_exists = connection.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='users'"
    ).fetchone()
    if users_table_exists is None:
        raise RuntimeError("應用資料庫 user_version 與 schema 不一致：找不到 users 資料表。")


def _reject_face_database(database_path: Path) -> None:
    """Refuse to migrate an existing face-recognition database as app data."""
    if not database_path.is_file():
        return

    connection: sqlite3.Connection | None = None
    try:
        read_only_uri = f"{database_path.resolve().as_uri()}?mode=ro"
        connection = sqlite3.connect(read_only_uri, uri=True, timeout=1.0)
        connection.execute("PRAGMA query_only=ON")
        table_names = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table' "
                "AND name IN ('people', 'face_embeddings')"
            ).fetchall()
        }
    except sqlite3.Error as exc:
        raise sqlite3.DatabaseError(
            f"無法唯讀確認既有 SQLite 資料庫類型，拒絕套用應用 migration：{exc}"
        ) from exc
    finally:
        if connection is not None:
            connection.close()

    if table_names == {"people", "face_embeddings"}:
        raise ValueError(
            "此檔案包含 people 與 face_embeddings，判定為既有人臉資料庫；"
            "拒絕作為應用資料庫開啟。"
        )


def open_app_db(path: Path) -> sqlite3.Connection:
    """Open an application database, apply migrations atomically, and enable foreign keys.

    The caller owns the returned connection and must close it. An existing face
    database may be inspected read-only for its schema signature, but it is never
    migrated or written through this application-database API.
    """
    database_path = Path(path).expanduser()
    if database_path.exists() and database_path.is_dir():
        raise IsADirectoryError(f"應用資料庫路徑是資料夾：{database_path}")
    _reject_face_database(database_path)
    database_path.parent.mkdir(parents=True, exist_ok=True)

    connection = sqlite3.connect(database_path, timeout=5.0)
    connection.row_factory = sqlite3.Row
    try:
        connection.execute("PRAGMA foreign_keys=ON")
        connection.execute("BEGIN IMMEDIATE")
        _apply_migrations(connection)
        connection.commit()
        return connection
    except Exception:
        if connection.in_transaction:
            connection.rollback()
        connection.close()
        raise
