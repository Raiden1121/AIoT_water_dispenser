import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from raspberry_pi.api.db import (
    CURRENT_SCHEMA_VERSION,
    MIGRATIONS_DIR,
    UnsupportedDatabaseVersionError,
    open_app_db,
)
from raspberry_pi.api.passwords import hash_password, verify_password


class AppDatabaseTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.database = Path(self.temporary_directory.name) / "data" / "app.sqlite3"

    def tearDown(self):
        self.temporary_directory.cleanup()

    def test_open_app_db_migrates_to_latest_schema_and_reopen_preserves_rows(self):
        connection = open_app_db(self.database)
        self.assertEqual(connection.execute("PRAGMA user_version").fetchone()[0], 2)
        self.assertEqual(connection.execute("PRAGMA foreign_keys").fetchone()[0], 1)
        connection.execute(
            """
            INSERT INTO users(username, display_name, password_hash, role, active, face_person_id)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            ("ada", "Ada", "$argon2id$test-hash", "admin", 1, 41),
        )
        connection.commit()
        connection.close()

        reopened = open_app_db(self.database)
        try:
            self.assertEqual(reopened.execute("PRAGMA user_version").fetchone()[0], 2)
            row = reopened.execute(
                "SELECT id, username, display_name, role, active, face_person_id FROM users"
            ).fetchone()
            self.assertEqual(tuple(row), (1, "ada", "Ada", "admin", 1, 41))
        finally:
            reopened.close()

    def test_schema_enforces_unique_username_face_id_and_valid_role_and_active(self):
        connection = open_app_db(self.database)
        try:
            connection.execute(
                "INSERT INTO users(username, display_name, password_hash, face_person_id) "
                "VALUES ('Ada', 'Ada', 'hash', 7)"
            )
            connection.execute(
                "INSERT INTO users(username, display_name, password_hash) "
                "VALUES ('user-two', 'User Two', 'hash')"
            )
            connection.execute(
                "INSERT INTO users(username, display_name, password_hash) "
                "VALUES ('user-three', 'User Three', 'hash')"
            )

            invalid_inserts = [
                "INSERT INTO users(username, display_name, password_hash) VALUES ('ada', 'Duplicate', 'hash')",
                "INSERT INTO users(username, display_name, password_hash, face_person_id) VALUES ('user-four', 'User Four', 'hash', 7)",
                "INSERT INTO users(username, display_name, password_hash, role) VALUES ('user-five', 'User Five', 'hash', 'owner')",
                "INSERT INTO users(username, display_name, password_hash, active) VALUES ('user-six', 'User Six', 'hash', 2)",
                "INSERT INTO users(username, display_name, password_hash) VALUES ('   ', 'Blank', 'hash')",
                "INSERT INTO users(username, display_name, password_hash) VALUES ('no-display', ' ', 'hash')",
            ]
            for statement in invalid_inserts:
                with self.subTest(statement=statement), self.assertRaises(sqlite3.IntegrityError):
                    connection.execute(statement)

            self.assertEqual(connection.execute("SELECT COUNT(*) FROM users").fetchone()[0], 3)
        finally:
            connection.close()

    def test_newer_schema_version_is_rejected_without_downgrade(self):
        self.database.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.database)) as connection:
            connection.execute("PRAGMA user_version = 9")

        with self.assertRaises(UnsupportedDatabaseVersionError):
            open_app_db(self.database)

        with closing(sqlite3.connect(self.database)) as connection:
            self.assertEqual(connection.execute("PRAGMA user_version").fetchone()[0], 9)
            self.assertEqual(
                connection.execute(
                    "SELECT COUNT(*) FROM sqlite_master WHERE type='table' AND name='users'"
                ).fetchone()[0],
                0,
            )

    def test_open_app_db_refuses_existing_face_schema_without_migration(self):
        self.database.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.database)) as connection:
            connection.executescript(
                """
                CREATE TABLE people (id INTEGER PRIMARY KEY, name TEXT NOT NULL);
                CREATE TABLE face_embeddings (
                    id INTEGER PRIMARY KEY,
                    person_id INTEGER NOT NULL,
                    embedding BLOB NOT NULL
                );
                INSERT INTO people(id, name) VALUES (7, 'Ada');
                INSERT INTO face_embeddings(person_id, embedding) VALUES (7, X'0102');
                """
            )
            connection.commit()

        with self.assertRaises(ValueError):
            open_app_db(self.database)

        with closing(sqlite3.connect(self.database)) as connection:
            self.assertEqual(connection.execute("PRAGMA user_version").fetchone()[0], 0)
            self.assertEqual(
                connection.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
                ).fetchall(),
                [("face_embeddings",), ("people",)],
            )
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM people").fetchone()[0], 1)
            self.assertEqual(
                connection.execute("SELECT COUNT(*) FROM face_embeddings").fetchone()[0],
                1,
            )

    def test_failed_migration_rolls_back_schema_and_version(self):
        with tempfile.TemporaryDirectory() as directory:
            migrations_directory = Path(directory)
            (migrations_directory / "001_users.sql").write_text(
                "CREATE TABLE partial_table (id INTEGER PRIMARY KEY);\n"
                "THIS IS NOT VALID SQL;\n",
                encoding="utf-8",
            )
            database = Path(directory) / "rollback.sqlite3"

            with patch("raspberry_pi.api.db.MIGRATIONS_DIR", migrations_directory):
                with self.assertRaises(sqlite3.OperationalError):
                    open_app_db(database)

            with closing(sqlite3.connect(database)) as connection:
                self.assertEqual(connection.execute("PRAGMA user_version").fetchone()[0], 0)
                self.assertEqual(
                    connection.execute(
                        "SELECT COUNT(*) FROM sqlite_master WHERE type='table' AND name='partial_table'"
                    ).fetchone()[0],
                    0,
                )

    def test_schema_version_constant_matches_migration_contract(self):
        self.assertEqual(CURRENT_SCHEMA_VERSION, 2)
        self.assertTrue((MIGRATIONS_DIR / "001_users.sql").name.endswith(".sql"))
        self.assertTrue((MIGRATIONS_DIR / "002_sessions.sql").name.endswith(".sql"))


class PasswordTests(unittest.TestCase):
    def test_hashes_with_argon2id_and_verifies_without_storing_plaintext(self):
        plain_password = "example-password-123"

        encoded = hash_password(plain_password)

        self.assertTrue(encoded.startswith("$argon2id$"))
        self.assertNotEqual(encoded, plain_password)
        self.assertTrue(verify_password(encoded, plain_password))
        self.assertFalse(verify_password(encoded, "incorrect-password"))
        self.assertFalse(verify_password("not-an-argon2-hash", plain_password))
        self.assertNotEqual(hash_password(plain_password), encoded)

    def test_empty_password_is_rejected_for_hashing_and_verification(self):
        with self.assertRaises(ValueError):
            hash_password("")
        self.assertFalse(verify_password("$argon2id$invalid", ""))


if __name__ == "__main__":
    unittest.main()
