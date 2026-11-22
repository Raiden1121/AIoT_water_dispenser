import tempfile
import unittest
from contextlib import closing
from datetime import datetime
from pathlib import Path
from uuid import uuid4
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient

from raspberry_pi.api.app import create_app
from raspberry_pi.api.db import open_app_db
from raspberry_pi.api.passwords import hash_password
from raspberry_pi.api.statistics import MAX_PAGE_SIZE


SESSION_SECRET = "test-only-session-secret-with-at-least-32-bytes"
SAME_ORIGIN = {"Origin": "http://testserver"}
TEST_DAY = "2026-11-21"


class FakeMonotonicClock:
    def __init__(self, now=100.0):
        self.now = now

    def __call__(self):
        return self.now


class StaticStatusReader:
    def __init__(self, snapshot=None, error=None):
        self.snapshot = snapshot
        self.error = error

    def read(self):
        if self.error is not None:
            raise self.error
        return self.snapshot


class ReadOnlyApiRouteTests(unittest.TestCase):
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
            self._insert_dispenses(connection)
            connection.commit()

        self.clock = FakeMonotonicClock()
        self.app = create_app(
            db_path=self.database,
            session_secret=SESSION_SECRET,
            monotonic_clock=self.clock,
        )
        self.client_context = TestClient(self.app)
        self.client = self.client_context.__enter__()

    def tearDown(self):
        self.client_context.__exit__(None, None, None)
        self.temporary_directory.cleanup()

    @staticmethod
    def _insert_dispenses(connection):
        records = (
            # Ada: two completed records and one interrupted unknown-volume record.
            (1, "2026-11-21T03:50:00.000000Z", "2026-11-21T04:05:00.000000Z", "completed", 20, 250.0, "level_reached"),
            (1, "2026-11-21T04:10:00.000000Z", "2026-11-21T04:15:00.000000Z", "completed", 8, 100.0, "cup_removed"),
            (1, "2026-11-21T04:20:00.000000Z", "2026-11-21T04:21:00.000000Z", "interrupted", 0, None, "restart"),
            # Grace: a different user's record on the same Taiwan calendar day.
            (2, "2026-11-21T04:40:00.000000Z", "2026-11-21T04:50:00.000000Z", "completed", 40, 900.0, "level_reached"),
            # Ada: a previous Taiwan calendar day.
            (1, "2026-11-20T03:40:00.000000Z", "2026-11-20T03:45:00.000000Z", "completed", 10, 400.0, "level_reached"),
        )
        connection.executemany(
            """
            INSERT INTO dispense_sessions(
                session_id, user_id, started_at_utc, ended_at_utc, status,
                pulses, volume_ml, stop_reason
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (str(uuid4()), user_id, started, ended, status, pulses, volume, reason)
                for user_id, started, ended, status, pulses, volume, reason in records
            ],
        )

    @staticmethod
    def credentials(username="ada", password="ada password"):
        return {"username": username, "password": password}

    def login(self, username="ada", password="ada password"):
        return self.client.post(
            "/login",
            json=self.credentials(username, password),
            headers=SAME_ORIGIN,
        )

    def test_protected_data_and_status_routes_require_login(self):
        paths = (
            "/api/device/status",
            "/api/me/summary",
            f"/api/me/dispenses?start={TEST_DAY}&end={TEST_DAY}",
            f"/api/admin/dispenses?start={TEST_DAY}&end={TEST_DAY}",
        )

        responses = [self.client.get(path) for path in paths]

        self.assertEqual([response.status_code for response in responses], [401] * 4)

    def test_user_summary_uses_authenticated_user_and_taipei_day(self):
        self.assertEqual(self.login().status_code, 200)

        response = self.client.get(f"/api/me/summary?day={TEST_DAY}&user_id=2")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {
            "day": TEST_DAY,
            "count": 2,
            "volume_ml": 350.0,
        })

    def test_user_history_ignores_user_id_injected_in_query(self):
        self.assertEqual(self.login().status_code, 200)

        response = self.client.get(
            f"/api/me/dispenses?start={TEST_DAY}&end={TEST_DAY}&user_id=2"
        )

        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(len(body["items"]), 3)
        self.assertEqual({item["user_id"] for item in body["items"]}, {1})
        self.assertEqual(body["limit"], 50)
        self.assertEqual(body["offset"], 0)
        self.assertTrue(all("password_hash" not in item for item in body["items"]))

    def test_user_history_is_ordered_and_returns_only_ended_records(self):
        self.assertEqual(self.login().status_code, 200)

        response = self.client.get(
            f"/api/me/dispenses?start={TEST_DAY}&end={TEST_DAY}&limit=2&offset=0"
        )

        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["limit"], 2)
        self.assertEqual(len(body["items"]), 2)
        self.assertEqual(body["items"][0]["ended_at_utc"], "2026-11-21T04:21:00.000000Z")
        self.assertEqual(body["items"][1]["ended_at_utc"], "2026-11-21T04:15:00.000000Z")
        self.assertEqual(body["items"][0]["status"], "interrupted")
        self.assertIsNone(body["items"][0]["volume_ml"])

    def test_empty_day_returns_zero_summary_and_empty_history(self):
        self.assertEqual(self.login().status_code, 200)

        summary = self.client.get("/api/me/summary?day=2026-11-22")
        history = self.client.get(
            "/api/me/dispenses?start=2026-11-22&end=2026-11-22"
        )

        self.assertEqual(summary.status_code, 200)
        self.assertEqual(summary.json(), {
            "day": "2026-11-22",
            "count": 0,
            "volume_ml": 0.0,
        })
        self.assertEqual(history.status_code, 200)
        self.assertEqual(history.json()["items"], [])

    def test_personal_data_and_device_status_responses_are_not_cached(self):
        self.assertEqual(self.login().status_code, 200)
        responses = (
            self.client.get("/api/device/status"),
            self.client.get("/api/me/summary"),
            self.client.get(f"/api/me/dispenses?start={TEST_DAY}&end={TEST_DAY}"),
        )

        self.assertTrue(all(response.status_code == 200 for response in responses))
        self.assertTrue(all(response.headers["cache-control"] == "no-store" for response in responses))

    def test_summary_defaults_to_current_taipei_date(self):
        self.assertEqual(self.login().status_code, 200)

        response = self.client.get("/api/me/summary")

        self.assertEqual(response.status_code, 200)
        expected_today = datetime.now(ZoneInfo("Asia/Taipei")).date().isoformat()
        self.assertEqual(response.json()["day"], expected_today)

    def test_user_cannot_read_admin_listing(self):
        self.assertEqual(self.login().status_code, 200)

        response = self.client.get(
            f"/api/admin/dispenses?start={TEST_DAY}&end={TEST_DAY}"
        )

        self.assertEqual(response.status_code, 403)

    def test_admin_can_list_all_or_filter_a_user(self):
        self.assertEqual(self.login("admin", "admin password").status_code, 200)

        all_records = self.client.get(
            f"/api/admin/dispenses?start={TEST_DAY}&end={TEST_DAY}"
        )
        ada_records = self.client.get(
            f"/api/admin/dispenses?start={TEST_DAY}&end={TEST_DAY}&user_id=1"
        )

        self.assertEqual(all_records.status_code, 200)
        self.assertEqual({item["user_id"] for item in all_records.json()["items"]}, {1, 2})
        self.assertEqual(ada_records.status_code, 200)
        self.assertEqual(len(ada_records.json()["items"]), 3)
        self.assertEqual({item["user_id"] for item in ada_records.json()["items"]}, {1})

    def test_invalid_summary_date_returns_422(self):
        self.assertEqual(self.login().status_code, 200)

        for day in ("2026-02-30", "20261121", "not-a-date"):
            with self.subTest(day=day):
                response = self.client.get(f"/api/me/summary?day={day}")
                self.assertEqual(response.status_code, 422)

    def test_invalid_history_date_range_returns_422(self):
        self.assertEqual(self.login().status_code, 200)
        cases = (
            ("2026-11-22", "2026-11-21"),
            ("2026-02-30", "2026-03-01"),
            ("2025-01-01", "2026-01-02"),
        )

        for start, end in cases:
            with self.subTest(start=start, end=end):
                response = self.client.get(
                    f"/api/me/dispenses?start={start}&end={end}"
                )
                self.assertEqual(response.status_code, 422)

    def test_pagination_bounds_return_422(self):
        self.assertEqual(self.login().status_code, 200)
        base = f"/api/me/dispenses?start={TEST_DAY}&end={TEST_DAY}"

        for query in ("limit=0", f"limit={MAX_PAGE_SIZE + 1}", "offset=-1"):
            with self.subTest(query=query):
                response = self.client.get(f"{base}&{query}")
                self.assertEqual(response.status_code, 422)

    def test_read_only_database_error_returns_503(self):
        self.assertEqual(self.login().status_code, 200)
        self.database.unlink()

        response = self.client.get("/api/me/summary")

        self.assertEqual(response.status_code, 503)

    def test_openapi_declares_read_only_routes_without_control_or_face_routes(self):
        paths = set(self.app.openapi()["paths"])

        self.assertEqual(paths, {
            "/login",
            "/logout",
            "/api/auth/me",
            "/api/device/status",
            "/api/me/summary",
            "/api/me/dispenses",
            "/api/admin/dispenses",
        })
        self.assertNotIn("/api/pump", paths)
        self.assertNotIn("/api/faces", paths)

    def test_openapi_documents_parameters_auth_errors_and_response_fields(self):
        specification = self.app.openapi()
        summary = specification["paths"]["/api/me/summary"]["get"]
        personal_history = specification["paths"]["/api/me/dispenses"]["get"]
        admin_history = specification["paths"]["/api/admin/dispenses"]["get"]
        device_status = specification["paths"]["/api/device/status"]["get"]

        summary_parameters = {item["name"]: item for item in summary["parameters"]}
        self.assertIn("day", summary_parameters)
        self.assertFalse(summary_parameters["day"]["required"])
        self.assertIn("401", summary["responses"])
        self.assertIn("422", summary["responses"])

        personal_parameters = {item["name"]: item for item in personal_history["parameters"]}
        self.assertEqual(set(personal_parameters), {"start", "end", "limit", "offset"})
        self.assertTrue(personal_parameters["start"]["required"])
        self.assertTrue(personal_parameters["end"]["required"])
        self.assertEqual(personal_parameters["limit"]["schema"]["minimum"], 1)
        self.assertEqual(personal_parameters["limit"]["schema"]["maximum"], MAX_PAGE_SIZE)
        self.assertEqual(personal_parameters["offset"]["schema"]["minimum"], 0)
        self.assertIn("401", personal_history["responses"])
        self.assertIn("422", personal_history["responses"])

        admin_parameters = {item["name"]: item for item in admin_history["parameters"]}
        self.assertIn("user_id", admin_parameters)
        self.assertIn("403", admin_history["responses"])
        self.assertIn("401", admin_history["responses"])
        self.assertIn("422", admin_history["responses"])
        self.assertIn("401", device_status["responses"])

        schemas = specification["components"]["schemas"]
        item_properties = schemas["DispenseResponse"]["properties"]
        self.assertIn("volume_ml", item_properties)
        self.assertIn("stop_reason", item_properties)
        self.assertNotIn("password_hash", item_properties)
        self.assertNotIn("face_embedding", item_properties)

    def _status_client(self, reader):
        app = create_app(
            db_path=self.database,
            session_secret=SESSION_SECRET,
            monotonic_clock=self.clock,
            status_reader=reader,
            status_max_age_seconds=5.0,
        )
        context = TestClient(app)
        client = context.__enter__()
        return context, client

    def _status_snapshot(self, **overrides):
        snapshot = {
            "boot_id": "boot-test-1",
            "sequence": 7,
            "updated_monotonic": 98.0,
            "updated_at_utc": "2026-11-21T04:50:00.000000Z",
            "state": "dispensing",
            "pump_commanded_on": True,
            "fault_code": None,
            "current_volume_ml": 120.0,
            "active_user_id": 2,
        }
        snapshot.update(overrides)
        return snapshot

    def test_status_reader_can_be_injected_and_hides_another_users_identity(self):
        reader = StaticStatusReader(self._status_snapshot())
        context, client = self._status_client(reader)
        try:
            self.assertEqual(
                client.post(
                    "/login",
                    json=self.credentials("ada", "ada password"),
                    headers=SAME_ORIGIN,
                ).status_code,
                200,
            )

            response = client.get("/api/device/status")

            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()["state"], "dispensing")
            self.assertTrue(response.json()["is_online"])
            self.assertTrue(response.json()["pump_commanded_on"])
            self.assertIsNone(response.json()["active_user_id"])
        finally:
            context.__exit__(None, None, None)

    def test_admin_can_see_active_user_id_in_current_device_snapshot(self):
        reader = StaticStatusReader(self._status_snapshot())
        context, client = self._status_client(reader)
        try:
            self.assertEqual(
                client.post(
                    "/login",
                    json=self.credentials("admin", "admin password"),
                    headers=SAME_ORIGIN,
                ).status_code,
                200,
            )

            response = client.get("/api/device/status")

            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()["active_user_id"], 2)
        finally:
            context.__exit__(None, None, None)

    def test_stale_or_future_status_snapshot_is_reported_offline(self):
        snapshots = (
            self._status_snapshot(updated_monotonic=90.0),
            self._status_snapshot(updated_monotonic=101.0),
        )
        for snapshot in snapshots:
            with self.subTest(updated_monotonic=snapshot["updated_monotonic"]):
                context, client = self._status_client(StaticStatusReader(snapshot))
                try:
                    self.assertEqual(
                        client.post(
                            "/login",
                            json=self.credentials(),
                            headers=SAME_ORIGIN,
                        ).status_code,
                        200,
                    )

                    response = client.get("/api/device/status")

                    self.assertEqual(response.status_code, 200)
                    self.assertFalse(response.json()["is_online"])
                    self.assertEqual(response.json()["state"], "offline")
                    self.assertFalse(response.json()["pump_commanded_on"])
                    self.assertIsNone(response.json()["current_volume_ml"])
                    self.assertIsNone(response.json()["active_user_id"])
                finally:
                    context.__exit__(None, None, None)

    def test_missing_or_failing_status_reader_returns_offline(self):
        self.assertEqual(self.login().status_code, 200)
        unavailable = self.client.get("/api/device/status")
        self.assertEqual(unavailable.status_code, 200)
        self.assertFalse(unavailable.json()["is_online"])
        self.assertEqual(unavailable.json()["state"], "offline")
        self.assertFalse(unavailable.json()["pump_commanded_on"])

        context, client = self._status_client(StaticStatusReader(error=OSError("unavailable")))
        try:
            self.assertEqual(
                client.post(
                    "/login",
                    json=self.credentials(),
                    headers=SAME_ORIGIN,
                ).status_code,
                200,
            )
            response = client.get("/api/device/status")
            self.assertEqual(response.status_code, 200)
            self.assertFalse(response.json()["is_online"])
            self.assertEqual(response.json()["state"], "offline")
        finally:
            context.__exit__(None, None, None)


if __name__ == "__main__":
    unittest.main()
