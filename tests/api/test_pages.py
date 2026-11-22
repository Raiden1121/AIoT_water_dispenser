import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from fastapi.testclient import TestClient

from raspberry_pi.api.app import create_app
from raspberry_pi.api.db import open_app_db
from raspberry_pi.api.passwords import hash_password


SESSION_SECRET = "test-only-session-secret-with-at-least-32-bytes"
SAME_ORIGIN = {"Origin": "http://testserver"}


class PageRouteTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.database = Path(self.temporary_directory.name) / "app.sqlite3"
        with closing(open_app_db(self.database)) as connection:
            connection.executemany(
                """
                INSERT INTO users(username, display_name, password_hash, role, active)
                VALUES (?, ?, ?, ?, 1)
                """,
                (
                    ("ada", "Ada Lovelace", hash_password("ada password"), "user"),
                    ("grace", "Grace Hopper", hash_password("grace password"), "user"),
                    ("admin", "System Admin", hash_password("admin password"), "admin"),
                ),
            )
            connection.commit()

        self.app = create_app(db_path=self.database, session_secret=SESSION_SECRET)
        self.client_context = TestClient(self.app)
        self.client = self.client_context.__enter__()

    def tearDown(self):
        self.client_context.__exit__(None, None, None)
        self.temporary_directory.cleanup()

    def login(self, username="ada", password="ada password"):
        return self.client.post(
            "/login",
            json={"username": username, "password": password},
            headers=SAME_ORIGIN,
        )

    def test_unauthenticated_pages_redirect_to_login_without_caching(self):
        for path in ("/dashboard", "/admin"):
            with self.subTest(path=path):
                response = self.client.get(path, follow_redirects=False)

                self.assertEqual(response.status_code, 303)
                self.assertEqual(response.headers["location"], "/login")
                self.assertEqual(response.headers["cache-control"], "no-store")

    def test_successful_login_page_navigates_to_the_personal_dashboard(self):
        response = self.client.get("/login")

        self.assertEqual(response.status_code, 200)
        self.assertIn('window.location.assign("/dashboard")', response.text)

    def test_user_dashboard_shows_only_the_signed_in_users_navigation(self):
        self.assertEqual(self.login().status_code, 200)

        response = self.client.get("/dashboard")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["cache-control"], "no-store")
        self.assertIn("Ada Lovelace", response.text)
        self.assertNotIn("Grace Hopper", response.text)
        self.assertNotIn('href="/admin"', response.text)
        self.assertIn('id="today-volume"', response.text)
        self.assertIn('id="today-count"', response.text)
        self.assertIn("取水量", response.text)
        self.assertNotIn("飲用量", response.text)

    def test_user_is_denied_admin_page_and_admin_can_open_it(self):
        self.assertEqual(self.login().status_code, 200)

        denied = self.client.get("/admin")

        self.assertEqual(denied.status_code, 403)
        self.client.post("/logout", headers=SAME_ORIGIN)
        self.assertEqual(self.login("admin", "admin password").status_code, 200)

        response = self.client.get("/admin")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["cache-control"], "no-store")
        self.assertIn("管理員", response.text)
        self.assertIn('href="/dashboard"', response.text)
        self.assertIn('id="admin-records"', response.text)

    def test_dashboard_empty_summary_is_zero_and_status_starts_offline(self):
        self.assertEqual(self.login().status_code, 200)

        summary = self.client.get("/api/me/summary?day=2026-11-22")
        response = self.client.get("/dashboard")

        self.assertEqual(summary.status_code, 200)
        self.assertEqual(summary.json(), {
            "day": "2026-11-22",
            "count": 0,
            "volume_ml": 0.0,
        })
        self.assertEqual(response.status_code, 200)
        self.assertIn('data-device-state="offline"', response.text)
        self.assertIn("離線", response.text)
        self.assertIn('id="device-state"', response.text)

    def test_page_assets_are_served_locally_and_polling_clears_stale_status(self):
        self.assertEqual(self.login().status_code, 200)
        page = self.client.get("/dashboard")
        css = self.client.get("/static/styles.css")
        javascript = self.client.get("/static/app.js")

        self.assertEqual(page.status_code, 200)
        self.assertIn('href="/static/styles.css"', page.text)
        self.assertIn('src="/static/app.js"', page.text)
        self.assertNotIn("cdn.", page.text.lower())
        self.assertEqual(css.status_code, 200)
        self.assertIn("text/css", css.headers["content-type"])
        self.assertIn("@media", css.text)
        self.assertIn(".button[hidden]", css.text)
        self.assertEqual(javascript.status_code, 200)
        self.assertIn("/api/device/status", javascript.text)
        self.assertIn("/api/me/summary", javascript.text)
        self.assertIn("/api/me/dispenses", javascript.text)
        self.assertIn("/api/admin/dispenses", javascript.text)
        self.assertIn("visibilitychange", javascript.text)
        self.assertIn("離線", javascript.text)


if __name__ == "__main__":
    unittest.main()
