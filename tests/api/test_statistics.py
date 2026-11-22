import tempfile
import unittest
from pathlib import Path

from raspberry_pi.api.db import open_app_db
from raspberry_pi.api.statistics import (
    get_admin_dispenses,
    get_admin_fault_events,
    get_daily_summary,
    get_user_dispenses,
)


class StatisticsTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.database_path = Path(self.temporary_directory.name) / "app.sqlite3"
        self.connection = open_app_db(self.database_path)
        self.connection.executemany(
            "INSERT INTO users(username, display_name, password_hash) "
            "VALUES (?, ?, 'test-hash')",
            (("ada", "Ada",), ("grace", "Grace",)),
        )
        self.connection.commit()

    def tearDown(self):
        self.connection.close()
        self.temporary_directory.cleanup()

    def insert_session(
        self,
        session_id,
        user_id,
        *,
        started_at_utc="2026-11-20T15:00:00.000000Z",
        ended_at_utc="2026-11-20T15:30:00.000000Z",
        status="completed",
        pulses=10,
        volume_ml=100.0,
        stop_reason="level_reached",
    ):
        self.connection.execute(
            """
            INSERT INTO dispense_sessions(
                session_id, user_id, started_at_utc, ended_at_utc,
                status, pulses, volume_ml, stop_reason
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                session_id,
                user_id,
                started_at_utc,
                ended_at_utc,
                status,
                pulses,
                volume_ml,
                stop_reason,
            ),
        )
        self.connection.commit()

    def insert_fault(self, occurred_at_utc, fault_code, summary, session_id=None):
        self.connection.execute(
            """
            INSERT INTO fault_events(occurred_at_utc, fault_code, session_id, summary)
            VALUES (?, ?, ?, ?)
            """,
            (occurred_at_utc, fault_code, session_id, summary),
        )
        self.connection.commit()

    def test_daily_summary_uses_ended_at_and_taipei_midnight_boundaries(self):
        self.insert_session(
            "00000000-0000-0000-0000-000000000001",
            1,
            started_at_utc="2026-11-20T15:58:00.000000Z",
            ended_at_utc="2026-11-20T15:59:00.000000Z",
            volume_ml=120.0,
        )
        self.insert_session(
            "00000000-0000-0000-0000-000000000002",
            1,
            started_at_utc="2026-11-20T15:59:30.000000Z",
            ended_at_utc="2026-11-20T16:01:00.000000Z",
            volume_ml=250.0,
        )
        self.insert_session(
            "00000000-0000-0000-0000-000000000003",
            1,
            ended_at_utc="2026-11-20T15:59:59.999999Z",
            volume_ml=10.0,
        )
        self.insert_session(
            "00000000-0000-0000-0000-000000000004",
            1,
            ended_at_utc="2026-11-20T16:00:00.000000Z",
            volume_ml=20.0,
        )

        november_20 = get_daily_summary(self.connection, 1, "2026-11-20")
        november_21 = get_daily_summary(self.connection, 1, "2026-11-21")

        self.assertEqual(
            (november_20.day, november_20.count, november_20.volume_ml),
            ("2026-11-20", 2, 130.0),
        )
        self.assertEqual(
            (november_21.day, november_21.count, november_21.volume_ml),
            ("2026-11-21", 2, 270.0),
        )

    def test_daily_summary_counts_only_completed_sessions_with_positive_volume(self):
        self.insert_session(
            "00000000-0000-0000-0000-000000000011", 1, volume_ml=125.0
        )
        self.insert_session(
            "00000000-0000-0000-0000-000000000012", 1, volume_ml=0.0
        )
        self.insert_session(
            "00000000-0000-0000-0000-000000000013", 1, volume_ml=None
        )
        self.insert_session(
            "00000000-0000-0000-0000-000000000014",
            1,
            status="interrupted",
            volume_ml=400.0,
            stop_reason="cup_removed",
        )
        self.insert_session(
            "00000000-0000-0000-0000-000000000015",
            1,
            status="failed",
            volume_ml=500.0,
            stop_reason="database_error",
        )
        self.insert_session(
            "00000000-0000-0000-0000-000000000016",
            1,
            ended_at_utc=None,
            status="running",
            volume_ml=None,
            stop_reason=None,
        )
        self.insert_session(
            "00000000-0000-0000-0000-000000000017", 2, volume_ml=900.0
        )

        summary = get_daily_summary(self.connection, 1, "2026-11-20")

        self.assertEqual((summary.count, summary.volume_ml), (1, 125.0))

    def test_user_history_is_scoped_and_admin_history_can_filter_users(self):
        self.insert_session(
            "00000000-0000-0000-0000-000000000021",
            1,
            ended_at_utc="2026-11-20T15:30:00.000000Z",
        )
        self.insert_session(
            "00000000-0000-0000-0000-000000000023",
            1,
            ended_at_utc="2026-11-20T15:30:00.000000Z",
            status="interrupted",
            volume_ml=None,
            stop_reason="restart",
        )
        self.insert_session(
            "00000000-0000-0000-0000-000000000022",
            2,
            ended_at_utc="2026-11-20T15:30:00.000000Z",
        )

        user_records = get_user_dispenses(
            self.connection, 1, "2026-11-20", "2026-11-20"
        )
        all_records = get_admin_dispenses(
            self.connection, "2026-11-20", "2026-11-20"
        )
        filtered_records = get_admin_dispenses(
            self.connection, "2026-11-20", "2026-11-20", user_id=2
        )

        self.assertEqual(
            [record.session_id for record in user_records],
            [
                "00000000-0000-0000-0000-000000000023",
                "00000000-0000-0000-0000-000000000021",
            ],
        )
        self.assertEqual({record.user_id for record in user_records}, {1})
        self.assertEqual(
            [record.session_id for record in all_records],
            [
                "00000000-0000-0000-0000-000000000023",
                "00000000-0000-0000-0000-000000000022",
                "00000000-0000-0000-0000-000000000021",
            ],
        )
        self.assertEqual([record.user_id for record in filtered_records], [2])

    def test_history_pagination_uses_limit_and_offset(self):
        session_ids = (
            "00000000-0000-0000-0000-000000000031",
            "00000000-0000-0000-0000-000000000032",
            "00000000-0000-0000-0000-000000000033",
        )
        for session_id in session_ids:
            self.insert_session(
                session_id,
                1,
                ended_at_utc="2026-11-20T15:30:00.000000Z",
            )

        records = get_user_dispenses(
            self.connection,
            1,
            "2026-11-20",
            "2026-11-20",
            limit=1,
            offset=1,
        )

        self.assertEqual(
            [record.session_id for record in records],
            ["00000000-0000-0000-0000-000000000032"],
        )

    def test_admin_fault_history_uses_local_day_and_is_not_a_drinking_total(self):
        self.insert_fault("2026-11-20T15:59:00.000000Z", "no_flow", "No flow pulse")
        self.insert_fault("2026-11-20T16:01:00.000000Z", "timeout", "Pump timed out")
        self.insert_fault(
            "2026-11-20T16:02:00.000000Z", "sensor_fault", "Cup sensor fault"
        )

        november_20 = get_admin_fault_events(
            self.connection, "2026-11-20", "2026-11-20"
        )
        november_21 = get_admin_fault_events(
            self.connection, "2026-11-21", "2026-11-21"
        )
        summary = get_daily_summary(self.connection, 1, "2026-11-20")

        self.assertEqual([event.fault_code for event in november_20], ["no_flow"])
        self.assertEqual(
            [event.fault_code for event in november_21], ["sensor_fault", "timeout"]
        )
        self.assertEqual((summary.count, summary.volume_ml), (0, 0.0))

    def test_empty_local_date_returns_zero_summary_and_empty_history(self):
        summary = get_daily_summary(self.connection, 1, "2026-11-22")
        user_records = get_user_dispenses(
            self.connection, 1, "2026-11-22", "2026-11-22"
        )
        admin_records = get_admin_dispenses(
            self.connection, "2026-11-22", "2026-11-22"
        )
        faults = get_admin_fault_events(
            self.connection, "2026-11-22", "2026-11-22"
        )

        self.assertEqual(
            (summary.day, summary.count, summary.volume_ml),
            ("2026-11-22", 0, 0.0),
        )
        self.assertEqual(user_records, [])
        self.assertEqual(admin_records, [])
        self.assertEqual(faults, [])

    def test_invalid_date_ranges_and_too_wide_ranges_are_rejected(self):
        invalid_ranges = (
            ("2026-11-21", "2026-11-20"),
            ("2026-01-01", "2027-01-02"),
            ("20261120", "2026-11-20"),
            ("not-a-date", "2026-11-20"),
        )
        for start_day, end_day in invalid_ranges:
            with self.subTest(start_day=start_day, end_day=end_day):
                with self.assertRaises(ValueError):
                    get_user_dispenses(self.connection, 1, start_day, end_day)

        with self.assertRaises(ValueError):
            get_daily_summary(self.connection, 1, "2026-02-30")
        with self.assertRaises(ValueError):
            get_daily_summary(self.connection, 1, "0001-01-01")

    def test_history_accepts_366_local_days_and_rejects_367(self):
        records = get_user_dispenses(
            self.connection, 1, "2024-01-01", "2024-12-31"
        )
        self.assertEqual(records, [])

        with self.assertRaises(ValueError):
            get_user_dispenses(self.connection, 1, "2024-01-01", "2025-01-01")

    def test_invalid_user_ids_and_pagination_values_are_rejected(self):
        with self.assertRaises(ValueError):
            get_daily_summary(self.connection, 0, "2026-11-20")
        with self.assertRaises(ValueError):
            get_daily_summary(self.connection, True, "2026-11-20")
        with self.assertRaises(ValueError):
            get_daily_summary(self.connection, 1 << 63, "2026-11-20")

        for options in (
            {"limit": 101},
            {"limit": 0},
            {"limit": True},
            {"offset": -1},
            {"offset": True},
            {"offset": 1 << 63},
        ):
            with self.subTest(options=options):
                with self.assertRaises(ValueError):
                    get_user_dispenses(
                        self.connection, 1, "2026-11-20", "2026-11-20", **options
                    )


if __name__ == "__main__":
    unittest.main()
