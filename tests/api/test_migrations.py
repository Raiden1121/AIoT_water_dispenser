import importlib
import sqlite3
import tempfile
import unittest
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from raspberry_pi.api.db import MIGRATIONS_DIR, open_app_db


class SchemaV2MigrationTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.database = Path(self.temporary_directory.name) / "app.sqlite3"

    def tearDown(self):
        self.temporary_directory.cleanup()

    def initialize_v1(self):
        with closing(sqlite3.connect(self.database)) as connection:
            connection.executescript(
                (MIGRATIONS_DIR / "001_users.sql").read_text(encoding="utf-8")
            )
            connection.execute("PRAGMA user_version = 1")
            connection.execute(
                "INSERT INTO users(username, display_name, password_hash) "
                "VALUES ('ada', 'Ada', 'test-hash')"
            )
            connection.commit()

    def open_v2(self):
        connection = open_app_db(self.database)
        version = connection.execute("PRAGMA user_version").fetchone()[0]
        if version != 2:
            connection.close()
            self.fail(f"expected user_version=2, got {version}")
        return connection

    @staticmethod
    def insert_session(connection, **overrides):
        values = {
            "session_id": "00000000-0000-0000-0000-000000000001",
            "user_id": 1,
            "started_at_utc": "2026-11-22T00:00:00.000000Z",
            "ended_at_utc": None,
            "status": "running",
            "pulses": 0,
            "volume_ml": None,
            "stop_reason": None,
        }
        values.update(overrides)
        connection.execute(
            """
            INSERT INTO dispense_sessions(
                session_id, user_id, started_at_utc, ended_at_utc,
                status, pulses, volume_ml, stop_reason
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            tuple(values[key] for key in (
                "session_id", "user_id", "started_at_utc", "ended_at_utc",
                "status", "pulses", "volume_ml", "stop_reason",
            )),
        )

    def test_migrates_v1_preserving_users_and_creating_schema_and_indexes(self):
        self.initialize_v1()

        with closing(open_app_db(self.database)) as connection:
            self.assertEqual(connection.execute("PRAGMA user_version").fetchone()[0], 2)
            self.assertEqual(
                tuple(connection.execute(
                    "SELECT id, username, display_name FROM users WHERE id=1"
                ).fetchone()),
                (1, "ada", "Ada"),
            )
            table_names = {
                row[0]
                for row in connection.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                )
            }
            self.assertIn("dispense_sessions", table_names)
            self.assertIn("fault_events", table_names)

            session_columns = {
                row[1]
                for row in connection.execute("PRAGMA table_info(dispense_sessions)")
            }
            self.assertTrue({
                "session_id", "user_id", "started_at_utc", "ended_at_utc",
                "status", "pulses", "volume_ml", "stop_reason",
            }.issubset(session_columns))
            fault_columns = {
                row[1]
                for row in connection.execute("PRAGMA table_info(fault_events)")
            }
            self.assertTrue({
                "id", "occurred_at_utc", "fault_code", "session_id", "summary",
                "resolution_status", "resolved_at_utc",
            }.issubset(fault_columns))
            self.assertFalse({"image", "photo", "embedding"} & session_columns)
            self.assertFalse({"image", "photo", "embedding"} & fault_columns)

            index_names = {
                row[0]
                for row in connection.execute(
                    "SELECT name FROM sqlite_master WHERE type='index'"
                )
            }
            self.assertTrue({
                "idx_dispense_sessions_user_started_at",
                "idx_dispense_sessions_status_started_at",
                "idx_fault_events_session_occurred_at",
                "idx_fault_events_resolution_time",
            }.issubset(index_names))

    def test_reopening_v2_preserves_session_and_fault_rows(self):
        self.initialize_v1()
        with closing(self.open_v2()) as connection:
            self.insert_session(connection)
            connection.execute(
                """
                INSERT INTO fault_events(occurred_at_utc, fault_code, session_id, summary)
                VALUES ('2026-11-22T00:01:00.000000Z', 'no_flow',
                        '00000000-0000-0000-0000-000000000001', 'No pulse received')
                """
            )
            connection.commit()

        with closing(open_app_db(self.database)) as reopened:
            self.assertEqual(reopened.execute("PRAGMA user_version").fetchone()[0], 2)
            self.assertEqual(
                reopened.execute("SELECT COUNT(*) FROM dispense_sessions").fetchone()[0],
                1,
            )
            self.assertEqual(
                tuple(reopened.execute(
                    "SELECT fault_code, resolution_status FROM fault_events"
                ).fetchone()),
                ("no_flow", "open"),
            )

    def test_canonical_timestamps_sort_and_filter_chronologically(self):
        self.initialize_v1()
        models = importlib.import_module("raspberry_pi.api.models")
        base_time = datetime(2026, 11, 22, 0, 0, 0, tzinfo=timezone.utc)
        base_timestamp = models.format_utc_timestamp(base_time)
        later_timestamp = models.format_utc_timestamp(
            base_time + timedelta(microseconds=1)
        )

        with closing(self.open_v2()) as connection:
            self.insert_session(
                connection,
                session_id="00000000-0000-0000-0000-000000000011",
                started_at_utc=base_timestamp,
            )
            self.insert_session(
                connection,
                session_id="00000000-0000-0000-0000-000000000012",
                started_at_utc=later_timestamp,
            )
            connection.commit()

            ordered = connection.execute(
                "SELECT started_at_utc FROM dispense_sessions "
                "ORDER BY started_at_utc"
            ).fetchall()
            included = connection.execute(
                "SELECT started_at_utc FROM dispense_sessions "
                "WHERE started_at_utc >= ? ORDER BY started_at_utc",
                (base_timestamp,),
            ).fetchall()

        self.assertEqual(base_timestamp, "2026-11-22T00:00:00.000000Z")
        self.assertEqual(later_timestamp, "2026-11-22T00:00:00.000001Z")
        self.assertEqual([row[0] for row in ordered], [base_timestamp, later_timestamp])
        self.assertEqual([row[0] for row in included], [base_timestamp, later_timestamp])

    def test_session_constraints_and_unknown_volume(self):
        self.initialize_v1()
        with closing(self.open_v2()) as connection:
            self.insert_session(connection)
            connection.commit()

            invalid_rows = [
                {"session_id": "not-a-uuid"},
                {"session_id": "00000000-0000-0000-0000-000000000001"},
                {"session_id": "00000000-0000-0000-0000-000000000002", "user_id": 999},
                {"session_id": "00000000-0000-0000-0000-000000000003", "pulses": -1},
                {"session_id": "00000000-0000-0000-0000-000000000010", "pulses": 1.5},
                {
                    "session_id": "00000000-0000-0000-0000-000000000004",
                    "status": "failed",
                    "ended_at_utc": "2026-11-22T00:01:00.000000Z",
                    "volume_ml": -0.1,
                },
                {"session_id": "00000000-0000-0000-0000-000000000005", "status": "paused"},
                {
                    "session_id": "00000000-0000-0000-0000-000000000009",
                    "started_at_utc": "2026-11-22T00:00:00Z",
                },
                {
                    "session_id": "00000000-0000-0000-0000-000000000006",
                    "ended_at_utc": "2026-11-22T00:01:00.000000Z",
                },
                {
                    "session_id": "00000000-0000-0000-0000-000000000007",
                    "volume_ml": 50.0,
                },
            ]
            for values in invalid_rows:
                with self.subTest(values=values), self.assertRaises(sqlite3.IntegrityError):
                    self.insert_session(connection, **values)
                connection.rollback()

            self.insert_session(
                connection,
                session_id="00000000-0000-0000-0000-000000000008",
                ended_at_utc="2026-11-22T00:01:00.000000Z",
                status="interrupted",
                pulses=3,
                volume_ml=None,
                stop_reason="restart",
            )
            connection.commit()
            row = connection.execute(
                "SELECT status, pulses, volume_ml, stop_reason "
                "FROM dispense_sessions WHERE session_id=?",
                ("00000000-0000-0000-0000-000000000008",),
            ).fetchone()
            self.assertEqual(tuple(row), ("interrupted", 3, None, "restart"))

    def test_fault_events_support_open_resolved_and_optional_session(self):
        self.initialize_v1()
        with closing(self.open_v2()) as connection:
            connection.execute(
                """
                INSERT INTO fault_events(occurred_at_utc, fault_code, summary)
                VALUES ('2026-11-22T00:00:00.000000Z', 'camera_error', 'Camera unavailable')
                """
            )
            connection.execute(
                """
                INSERT INTO fault_events(
                    occurred_at_utc, fault_code, summary,
                    resolution_status, resolved_at_utc
                ) VALUES ('2026-11-22T00:00:00.000000Z', 'sensor_error', 'Sensor repaired',
                          'resolved', '2026-11-22T00:05:00.000000Z')
                """
            )
            connection.commit()
            rows = connection.execute(
                "SELECT resolution_status, resolved_at_utc FROM fault_events ORDER BY id"
            ).fetchall()
            self.assertEqual(
                [tuple(row) for row in rows],
                [("open", None), ("resolved", "2026-11-22T00:05:00.000000Z")],
            )
            with self.assertRaises(sqlite3.IntegrityError):
                connection.execute(
                    """
                    INSERT INTO fault_events(
                        occurred_at_utc, fault_code, summary,
                        resolution_status, resolved_at_utc
                    ) VALUES ('2026-11-22T00:00:00.000000Z', 'sensor_error', 'Missing time',
                              'resolved', NULL)
                    """
                )
            connection.rollback()
            with self.assertRaises(sqlite3.IntegrityError):
                connection.execute(
                    """
                    INSERT INTO fault_events(
                        occurred_at_utc, fault_code, session_id, summary
                    ) VALUES ('2026-11-22T00:00:00.000000Z', 'no_flow',
                              '00000000-0000-0000-0000-000000000099', 'Missing session')
                    """
                )

    def test_fault_events_reject_blank_text_and_unknown_resolution_status(self):
        self.initialize_v1()
        with closing(self.open_v2()) as connection:
            invalid_rows = [
                {"fault_code": "  ", "summary": "Sensor disconnected"},
                {"fault_code": "sensor_error", "summary": " \t "},
                {
                    "fault_code": "sensor_error",
                    "summary": "Invalid state",
                    "resolution_status": "ignored",
                },
            ]
            for row in invalid_rows:
                with self.subTest(row=row), self.assertRaises(sqlite3.IntegrityError):
                    connection.execute(
                        """
                        INSERT INTO fault_events(
                            occurred_at_utc, fault_code, summary, resolution_status
                        ) VALUES (?, ?, ?, ?)
                        """,
                        (
                            "2026-11-22T00:00:00.000000Z",
                            row["fault_code"],
                            row["summary"],
                            row.get("resolution_status", "open"),
                        ),
                    )
                connection.rollback()

    def test_failed_v2_migration_rolls_back_schema_version_and_user_data(self):
        self.initialize_v1()
        with tempfile.TemporaryDirectory() as migration_directory:
            migrations = Path(migration_directory)
            (migrations / "002_sessions.sql").write_text(
                "CREATE TABLE partial_v2_table (id INTEGER PRIMARY KEY);\n"
                "THIS IS NOT VALID SQL;\n",
                encoding="utf-8",
            )
            with patch("raspberry_pi.api.db.MIGRATIONS_DIR", migrations):
                with self.assertRaises(sqlite3.OperationalError):
                    unexpected_connection = open_app_db(self.database)
                    unexpected_connection.close()

        with closing(sqlite3.connect(self.database)) as connection:
            self.assertEqual(connection.execute("PRAGMA user_version").fetchone()[0], 1)
            self.assertEqual(
                connection.execute("SELECT username FROM users WHERE id=1").fetchone()[0],
                "ada",
            )
            table_names = {
                row[0]
                for row in connection.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                )
            }
            self.assertNotIn("partial_v2_table", table_names)
            self.assertNotIn("dispense_sessions", table_names)
            self.assertNotIn("fault_events", table_names)


class DataModelTests(unittest.TestCase):
    @staticmethod
    def load_models():
        try:
            return importlib.import_module("raspberry_pi.api.models")
        except ImportError as exc:
            raise AssertionError("P2-T01 data model API is not implemented") from exc

    def test_session_and_fault_enums_expose_schema_values(self):
        models = self.load_models()

        self.assertEqual(models.SessionStatus.RUNNING.value, "running")
        self.assertEqual(models.SessionStatus.COMPLETED.value, "completed")
        self.assertEqual(models.SessionStatus.INTERRUPTED.value, "interrupted")
        self.assertEqual(models.SessionStatus.FAILED.value, "failed")
        self.assertEqual(models.StopReason.LEVEL_REACHED.value, "level_reached")
        self.assertEqual(models.StopReason.RESTART.value, "restart")
        self.assertEqual(models.FaultResolutionStatus.OPEN.value, "open")
        self.assertEqual(models.FaultResolutionStatus.RESOLVED.value, "resolved")

    def test_utc_helpers_require_canonical_fixed_precision_utc_timestamps(self):
        models = self.load_models()

        expected = datetime(2026, 11, 22, 4, 5, 6, tzinfo=timezone.utc)
        self.assertEqual(
            models.parse_utc_timestamp("2026-11-22T04:05:06.000000Z"), expected
        )
        self.assertEqual(
            models.format_utc_timestamp(expected), "2026-11-22T04:05:06.000000Z"
        )
        taipei_time = datetime(
            2026, 11, 22, 12, 5, 6, tzinfo=timezone(timedelta(hours=8))
        )
        self.assertEqual(
            models.format_utc_timestamp(taipei_time),
            "2026-11-22T04:05:06.000000Z",
        )
        self.assertEqual(
            models.format_utc_timestamp(expected.replace(microsecond=1)),
            "2026-11-22T04:05:06.000001Z",
        )
        with self.assertRaises(ValueError):
            models.format_utc_timestamp(datetime(2026, 11, 22, 4, 5, 6))
        for noncanonical in (
            "2026-11-22T04:05:06Z",
            "20261122T040506.000000Z",
            "2026-11-22 04:05:06.000000Z",
            "2026-11-22T12:05:06.000000+08:00",
        ):
            with self.subTest(value=noncanonical), self.assertRaises(ValueError):
                models.parse_utc_timestamp(noncanonical)


if __name__ == "__main__":
    unittest.main()
