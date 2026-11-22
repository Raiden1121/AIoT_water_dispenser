import subprocess
import sqlite3
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from raspberry_pi.api.db import open_app_db
from raspberry_pi.api.manage_users import main
from raspberry_pi.api.passwords import verify_password


def create_face_database(path: Path, person_ids=(7, 19)) -> None:
    with closing(sqlite3.connect(path)) as connection:
        connection.executescript(
            """
            CREATE TABLE people (id INTEGER PRIMARY KEY, name TEXT NOT NULL);
            CREATE TABLE face_embeddings (
                id INTEGER PRIMARY KEY,
                person_id INTEGER NOT NULL,
                embedding BLOB NOT NULL
            );
            """
        )
        connection.executemany(
            "INSERT INTO people(id, name) VALUES (?, ?)",
            [(person_id, f"Person {person_id}") for person_id in person_ids],
        )
        connection.executemany(
            "INSERT INTO face_embeddings(person_id, embedding) VALUES (?, ?)",
            [(person_id, b"invalid-vector-is-never-loaded") for person_id in person_ids],
        )
        connection.commit()


class ManageUsersTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        root = Path(self.temporary_directory.name)
        self.app_database = root / "app.sqlite3"
        self.face_database = root / "faces.sqlite3"
        create_face_database(self.face_database)

    def tearDown(self):
        self.temporary_directory.cleanup()

    def test_local_management_module_does_not_require_ai_inference_packages(self):
        code = (
            "import sys; sys.modules['cv2'] = None; sys.modules['numpy'] = None; "
            "import raspberry_pi.api.manage_users"
        )
        repository_root = Path(__file__).resolve().parents[2]
        result = subprocess.run(
            [sys.executable, "-c", code],
            cwd=repository_root,
            capture_output=True,
            text=True,
            check=False,
        )

        self.assertEqual(result.returncode, 0, result.stderr)

    def run_cli(self, *arguments, passwords=()):
        values = iter(passwords)
        return main(
            ["--app-db", str(self.app_database), *arguments],
            password_reader=lambda _prompt: next(values),
        )

    @staticmethod
    def face_database_snapshot(path):
        with closing(sqlite3.connect(path)) as connection:
            return (
                connection.execute("PRAGMA user_version").fetchone()[0],
                tuple(
                    connection.execute(
                        "SELECT name, sql FROM sqlite_master "
                        "WHERE type='table' ORDER BY name"
                    ).fetchall()
                ),
                connection.execute("SELECT COUNT(*) FROM people").fetchone()[0],
                connection.execute("SELECT COUNT(*) FROM face_embeddings").fetchone()[0],
            )

    def create_user(self, username="ada", face_person_id=None, active=1):
        connection = open_app_db(self.app_database)
        try:
            connection.execute(
                """
                INSERT INTO users(username, display_name, password_hash, active, face_person_id)
                VALUES (?, ?, ?, ?, ?)
                """,
                (username, username.title(), "hash", active, face_person_id),
            )
            connection.commit()
        finally:
            connection.close()

    def test_create_user_prompts_twice_and_stores_only_argon2id_hash(self):
        exit_code = self.run_cli(
            "create",
            "--username",
            "ada",
            "--display-name",
            "Ada",
            "--role",
            "admin",
            passwords=("secret-pass", "secret-pass"),
        )

        self.assertEqual(exit_code, 0)
        with closing(open_app_db(self.app_database)) as connection:
            row = connection.execute(
                "SELECT username, display_name, password_hash, role, active, face_person_id "
                "FROM users"
            ).fetchone()
        self.assertEqual(row[0:2], ("ada", "Ada"))
        self.assertTrue(row[2].startswith("$argon2id$"))
        self.assertTrue(verify_password(row[2], "secret-pass"))
        self.assertNotIn("secret-pass", row[2])
        self.assertEqual(row[3:], ("admin", 1, None))

    def test_password_confirmation_mismatch_does_not_create_database(self):
        exit_code = self.run_cli(
            "create",
            "--username",
            "ada",
            "--display-name",
            "Ada",
            passwords=("first-pass", "second-pass"),
        )

        self.assertNotEqual(exit_code, 0)
        self.assertFalse(self.app_database.exists())

    def test_disable_user_is_idempotent_and_keeps_binding(self):
        self.create_user(face_person_id=7)

        first = self.run_cli("disable", "--user-id", "1")
        second = self.run_cli("disable", "--user-id", "1")

        self.assertEqual((first, second), (0, 0))
        with closing(open_app_db(self.app_database)) as connection:
            row = connection.execute(
                "SELECT active, face_person_id FROM users WHERE id=1"
            ).fetchone()
        self.assertEqual(tuple(row), (0, 7))

    def test_bind_checks_person_exists_without_loading_face_embeddings(self):
        self.create_user()

        exit_code = self.run_cli(
            "bind",
            "--user-id",
            "1",
            "--person-id",
            "7",
            "--face-db",
            str(self.face_database),
        )

        self.assertEqual(exit_code, 0)
        with closing(open_app_db(self.app_database)) as connection:
            self.assertEqual(
                connection.execute("SELECT face_person_id FROM users WHERE id=1").fetchone()[0],
                7,
            )
        with closing(sqlite3.connect(self.face_database)) as connection:
            self.assertEqual(
                connection.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
                ).fetchall(),
                [("face_embeddings",), ("people",)],
            )

    def test_bind_rejects_same_app_and_face_database_without_mutating_face_database(self):
        before = self.face_database_snapshot(self.face_database)

        exit_code = main(
            [
                "--app-db",
                str(self.face_database),
                "bind",
                "--user-id",
                "1",
                "--person-id",
                "7",
                "--face-db",
                str(self.face_database),
            ]
        )

        self.assertNotEqual(exit_code, 0)
        self.assertEqual(self.face_database_snapshot(self.face_database), before)

    def test_bind_rejects_symlink_and_hardlink_aliases(self):
        before = self.face_database_snapshot(self.face_database)
        root = self.face_database.parent
        aliases = []
        symlink = root / "faces-symlink.sqlite3"
        hardlink = root / "faces-hardlink.sqlite3"
        symlink.symlink_to(self.face_database)
        aliases.append(symlink)
        try:
            hardlink.hardlink_to(self.face_database)
            aliases.append(hardlink)
        except OSError:
            pass

        for alias in aliases:
            with self.subTest(alias=alias.name):
                exit_code = main(
                    [
                        "--app-db",
                        str(alias),
                        "bind",
                        "--user-id",
                        "1",
                        "--person-id",
                        "7",
                        "--face-db",
                        str(self.face_database),
                    ]
                )
                self.assertNotEqual(exit_code, 0)
                self.assertEqual(self.face_database_snapshot(self.face_database), before)

    def test_account_commands_cannot_use_face_database_as_app_database(self):
        before = self.face_database_snapshot(self.face_database)

        create_code = main(
            [
                "--app-db",
                str(self.face_database),
                "create",
                "--username",
                "ada",
                "--display-name",
                "Ada",
            ],
            password_reader=lambda _prompt: "test-password",
        )
        disable_code = main(
            ["--app-db", str(self.face_database), "disable", "--user-id", "1"]
        )

        self.assertNotEqual(create_code, 0)
        self.assertNotEqual(disable_code, 0)
        self.assertEqual(self.face_database_snapshot(self.face_database), before)

    def test_bind_rejects_unknown_person_without_changing_user(self):
        self.create_user()

        exit_code = self.run_cli(
            "bind",
            "--user-id",
            "1",
            "--person-id",
            "99",
            "--face-db",
            str(self.face_database),
        )

        self.assertNotEqual(exit_code, 0)
        with closing(open_app_db(self.app_database)) as connection:
            self.assertIsNone(
                connection.execute("SELECT face_person_id FROM users WHERE id=1").fetchone()[0]
            )

    def test_unique_binding_conflict_is_rejected_without_reassignment(self):
        self.create_user("ada", face_person_id=7)
        connection = open_app_db(self.app_database)
        try:
            connection.execute(
                "INSERT INTO users(username, display_name, password_hash) VALUES (?, ?, ?)",
                ("lin", "Lin", "hash"),
            )
            connection.commit()
        finally:
            connection.close()

        exit_code = self.run_cli(
            "bind",
            "--user-id",
            "2",
            "--person-id",
            "7",
            "--face-db",
            str(self.face_database),
        )

        self.assertNotEqual(exit_code, 0)
        with closing(open_app_db(self.app_database)) as connection:
            rows = connection.execute(
                "SELECT id, face_person_id FROM users ORDER BY id"
            ).fetchall()
        self.assertEqual([tuple(row) for row in rows], [(1, 7), (2, None)])

    def test_missing_user_cannot_be_disabled_or_bound(self):
        disable_code = self.run_cli("disable", "--user-id", "99")
        bind_code = self.run_cli(
            "bind",
            "--user-id",
            "99",
            "--person-id",
            "7",
            "--face-db",
            str(self.face_database),
        )

        self.assertNotEqual(disable_code, 0)
        self.assertNotEqual(bind_code, 0)


if __name__ == "__main__":
    unittest.main()
