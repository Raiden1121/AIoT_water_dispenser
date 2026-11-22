import os
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from raspberry_pi.api.app import create_app
from fastapi import Depends
from fastapi.testclient import TestClient

from raspberry_pi.api.auth import AuthenticatedUser, require_role
from raspberry_pi.api.db import MIGRATIONS_DIR, open_app_db
from raspberry_pi.api.passwords import hash_password


SESSION_SECRET = "test-only-session-secret-with-at-least-32-bytes"
SAME_ORIGIN = {"Origin": "http://testserver"}


class FakeMonotonicClock:
    def __init__(self):
        self.now = 100.0

    def __call__(self):
        return self.now

    def advance(self, seconds):
        self.now += seconds


class AuthenticationRouteTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.database = Path(self.temporary_directory.name) / "app.sqlite3"
        with closing(open_app_db(self.database)) as connection:
            connection.executemany(
                """
                INSERT INTO users(username, display_name, password_hash, role, active)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    ("ada", "Ada Lovelace", hash_password("correct horse battery"), "user", 1),
                    ("grace", "Grace Hopper", hash_password("admin password"), "admin", 1),
                    ("disabled", "Disabled User", hash_password("disabled password"), "user", 0),
                ),
            )
            connection.commit()

        self.clock = FakeMonotonicClock()
        self.app = create_app(
            db_path=self.database,
            session_secret=SESSION_SECRET,
            session_ttl_seconds=60,
            monotonic_clock=self.clock,
        )

        async def admin_probe(user: AuthenticatedUser = Depends(require_role("admin"))):
            return {"user_id": user.id, "role": user.role}

        self.app.add_api_route("/_test/admin", admin_probe, methods=["GET"])
        self.client_context = TestClient(self.app)
        self.client = self.client_context.__enter__()

    def tearDown(self):
        self.client_context.__exit__(None, None, None)
        self.temporary_directory.cleanup()

    @staticmethod
    def credentials(username="ada", password="correct horse battery"):
        return {"username": username, "password": password}

    def login(self, username="ada", password="correct horse battery"):
        return self.client.post(
            "/login", json=self.credentials(username, password), headers=SAME_ORIGIN
        )

    def test_login_page_is_served_from_local_template(self):
        response = self.client.get("/login")

        self.assertEqual(response.status_code, 200)
        self.assertIn("text/html", response.headers["content-type"])
        self.assertEqual(response.headers["cache-control"], "no-store")
        self.assertIn("登入", response.text)
        self.assertIn('name="username"', response.text)
        self.assertIn('name="password"', response.text)

    def test_login_creates_signed_http_only_lax_cookie_and_exposes_minimal_user(self):
        response = self.login()

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["cache-control"], "no-store")
        self.assertEqual(response.json()["user"], {
            "id": 1,
            "username": "ada",
            "display_name": "Ada Lovelace",
            "role": "user",
        })
        cookie_header = response.headers["set-cookie"]
        self.assertIn("HttpOnly", cookie_header)
        self.assertIn("SameSite=lax", cookie_header)
        self.assertIn("Max-Age=60", cookie_header)
        self.assertNotIn("Secure", cookie_header)
        self.assertNotIn("password_hash", response.text)
        self.assertNotIn(SESSION_SECRET, response.text)
        self.assertNotIn("face_person_id", response.text)

        cookie_value = self.client.cookies.get("aiot_session")
        self.assertIsNotNone(cookie_value)
        self.assertEqual(len(cookie_value.split(".")), 2)

        current_user = self.client.get("/api/auth/me")
        self.assertEqual(current_user.status_code, 200)
        self.assertEqual(current_user.headers["cache-control"], "no-store")
        self.assertNotIn("password_hash", current_user.text)

    def test_cookie_secure_can_be_enabled_for_https_deployment(self):
        secure_app = create_app(
            db_path=self.database,
            session_secret=SESSION_SECRET,
            cookie_secure=True,
        )
        with TestClient(secure_app) as client:
            response = client.post(
                "/login", json=self.credentials(), headers=SAME_ORIGIN
            )

        self.assertEqual(response.status_code, 200)
        self.assertIn("Secure", response.headers["set-cookie"])

    def test_missing_or_short_session_secret_rejects_app_creation(self):
        with patch.dict(os.environ, {"AIOT_SESSION_SECRET": ""}, clear=False):
            with self.assertRaisesRegex(ValueError, "AIOT_SESSION_SECRET"):
                create_app(db_path=self.database, session_secret=None)

        with self.assertRaisesRegex(ValueError, "至少 32"):
            create_app(db_path=self.database, session_secret="short")

    def test_unauthenticated_request_to_protected_api_returns_401(self):
        response = self.client.get("/api/auth/me")

        self.assertEqual(response.status_code, 401)
        self.assertNotIn("password_hash", response.text)

    def test_database_read_failure_fails_closed_with_503(self):
        self.assertEqual(self.login().status_code, 200)
        self.database.unlink()

        response = self.client.get("/api/auth/me")

        self.assertEqual(response.status_code, 503)
        self.assertNotIn("password_hash", response.text)

    def test_startup_rejects_missing_database_without_creating_it(self):
        missing_database = Path(self.temporary_directory.name) / "missing.sqlite3"
        app = create_app(db_path=missing_database, session_secret=SESSION_SECRET)

        with self.assertRaisesRegex(RuntimeError, "資料庫"):
            with TestClient(app):
                self.fail("A missing application database must fail startup")

        self.assertFalse(missing_database.exists())

    def test_startup_rejects_v1_database_without_migrating_it(self):
        v1_database = Path(self.temporary_directory.name) / "v1.sqlite3"
        with sqlite3.connect(v1_database) as connection:
            connection.executescript(
                (MIGRATIONS_DIR / "001_users.sql").read_text(encoding="utf-8")
            )
            connection.execute("PRAGMA user_version = 1")
            connection.execute(
                """INSERT INTO users(username, display_name, password_hash, role, active)
                   VALUES (?, ?, ?, 'user', 1)""",
                ("legacy", "Legacy User", hash_password("legacy password")),
            )

        app = create_app(db_path=v1_database, session_secret=SESSION_SECRET)
        with self.assertRaisesRegex(RuntimeError, "schema 版本"):
            with TestClient(app):
                self.fail("The API must require an explicitly upgraded app database")

        with sqlite3.connect(v1_database) as connection:
            self.assertEqual(connection.execute("PRAGMA user_version").fetchone()[0], 1)
            session_table = connection.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='dispense_sessions'"
            ).fetchone()
        self.assertIsNone(session_table)

    def test_startup_accepts_current_v2_database_without_changing_schema(self):
        with sqlite3.connect(self.database) as connection:
            before_version = connection.execute("PRAGMA user_version").fetchone()[0]
            before_tables = connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
            ).fetchall()

        app = create_app(db_path=self.database, session_secret=SESSION_SECRET)
        with TestClient(app) as client:
            self.assertEqual(client.get("/login").status_code, 200)

        with sqlite3.connect(self.database) as connection:
            after_version = connection.execute("PRAGMA user_version").fetchone()[0]
            after_tables = connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
            ).fetchall()

        self.assertEqual(after_version, before_version)
        self.assertEqual(after_tables, before_tables)

    def test_session_from_previous_api_process_is_rejected(self):
        self.assertEqual(self.login().status_code, 200)
        cookie_value = self.client.cookies.get("aiot_session")
        restarted_app = create_app(
            db_path=self.database,
            session_secret=SESSION_SECRET,
        )
        with TestClient(restarted_app) as restarted_client:
            restarted_client.cookies.set("aiot_session", cookie_value)

            response = restarted_client.get("/api/auth/me")

        self.assertEqual(response.status_code, 401)

    def test_wrong_unknown_and_disabled_accounts_share_failure_response(self):
        failures = [
            self.login("ada", "wrong password"),
            self.login("missing-user", "wrong password"),
            self.login("disabled", "disabled password"),
        ]

        self.assertEqual([response.status_code for response in failures], [401, 401, 401])
        self.assertEqual(len({response.text for response in failures}), 1)
        self.assertEqual(failures[0].json()["detail"], "帳號或密碼錯誤")
        self.assertIsNone(self.client.cookies.get("aiot_session"))

    def test_login_rejects_missing_or_cross_origin_origin_header(self):
        missing_origin = self.client.post("/login", json=self.credentials())
        cross_origin = self.client.post(
            "/login",
            json=self.credentials(),
            headers={"Origin": "https://attacker.example"},
        )

        self.assertEqual(missing_origin.status_code, 403)
        self.assertEqual(cross_origin.status_code, 403)
        self.assertIsNone(self.client.cookies.get("aiot_session"))

    def test_expired_session_is_rejected(self):
        response = self.login()
        self.assertEqual(response.status_code, 200)

        self.clock.advance(61)
        expired = self.client.get("/api/auth/me")

        self.assertEqual(expired.status_code, 401)

    def test_account_disabled_after_login_is_rejected_on_next_request(self):
        self.assertEqual(self.login().status_code, 200)
        with sqlite3.connect(self.database) as connection:
            connection.execute("UPDATE users SET active = 0 WHERE username = 'ada'")
            connection.commit()

        response = self.client.get("/api/auth/me")

        self.assertEqual(response.status_code, 401)

    def test_role_changes_are_read_from_database_on_every_request(self):
        self.assertEqual(self.login().status_code, 200)
        self.assertEqual(self.client.get("/_test/admin").status_code, 403)

        with sqlite3.connect(self.database) as connection:
            connection.execute("UPDATE users SET role = 'admin' WHERE username = 'ada'")
            connection.commit()

        promoted = self.client.get("/_test/admin")
        self.assertEqual(promoted.status_code, 200)
        self.assertEqual(promoted.json()["role"], "admin")

        with sqlite3.connect(self.database) as connection:
            connection.execute("UPDATE users SET role = 'user' WHERE username = 'ada'")
            connection.commit()

        demoted = self.client.get("/_test/admin")
        self.assertEqual(demoted.status_code, 403)
        self.assertEqual(self.client.get("/api/auth/me").json()["user"]["role"], "user")

    def test_logout_revokes_session_and_clears_cookie(self):
        self.assertEqual(self.login().status_code, 200)
        self.assertEqual(self.client.get("/api/auth/me").status_code, 200)
        signed_cookie_before_logout = self.client.cookies.get("aiot_session")

        response = self.client.post("/logout", headers=SAME_ORIGIN)

        self.assertEqual(response.status_code, 204)
        self.assertEqual(self.client.get("/api/auth/me").status_code, 401)
        self.assertIn("Max-Age=0", response.headers["set-cookie"])

        self.client.cookies.set("aiot_session", signed_cookie_before_logout)
        replayed = self.client.get("/api/auth/me")
        self.assertEqual(replayed.status_code, 401)

    def test_logout_rejects_cross_origin_request_without_revoking_session(self):
        self.assertEqual(self.login().status_code, 200)

        response = self.client.post(
            "/logout", headers={"Origin": "https://attacker.example"}
        )

        self.assertEqual(response.status_code, 403)
        self.assertEqual(self.client.get("/api/auth/me").status_code, 200)

    def test_tampered_cookie_is_rejected(self):
        self.assertEqual(self.login().status_code, 200)
        valid_cookie = self.client.cookies.get("aiot_session")
        self.client.cookies.set("aiot_session", valid_cookie[:-1] + ("A" if valid_cookie[-1] != "A" else "B"))

        response = self.client.get("/api/auth/me")

        self.assertEqual(response.status_code, 401)

    def test_app_does_not_expose_registration_route(self):
        paths = set(self.app.openapi()["paths"])

        self.assertNotIn("/register", paths)
        self.assertNotIn("/api/register", paths)
        self.assertIn("/api/auth/me", paths)
        self.assertNotIn("/api/pump", paths)


if __name__ == "__main__":
    unittest.main()
