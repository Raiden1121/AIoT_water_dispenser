import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from raspberry_pi.api.db import open_app_db
from raspberry_pi.api.repository import (
    SessionConflictError,
    SessionRepository,
    UserNotEligibleError,
)


class SessionRepositoryTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.database_path = Path(self.temporary_directory.name) / "app.sqlite3"
        self.connection = open_app_db(self.database_path)
        self.connection.executemany(
            "INSERT INTO users(username, display_name, password_hash, active) "
            "VALUES (?, ?, 'test-hash', ?)",
            (("ada", "Ada", 1), ("disabled", "Disabled", 0), ("grace", "Grace", 1)),
        )
        self.connection.commit()

    def tearDown(self):
        self.connection.close()
        self.temporary_directory.cleanup()

    def repository(self, *, busy_timeout_ms=250):
        return SessionRepository(self.connection, busy_timeout_ms=busy_timeout_ms)

    def test_begin_creates_running_session_and_identical_retry_is_not_new_authorization(self):
        repository = self.repository()
        session_id = "4b1d2f77-8a62-41ea-98d4-1d1faea56ad1"
        started_at_utc = "2026-11-22T03:04:05.123456Z"

        self.assertTrue(repository.begin_session(session_id, 1, started_at_utc))
        self.assertFalse(repository.begin_session(session_id, 1, started_at_utc))

        row = self.connection.execute(
            "SELECT user_id, started_at_utc, status FROM dispense_sessions WHERE session_id=?",
            (session_id,),
        ).fetchone()
        self.assertEqual(tuple(row), (1, started_at_utc, "running"))
        self.assertEqual(
            self.connection.execute(
                "SELECT COUNT(*) FROM dispense_sessions WHERE session_id=?", (session_id,)
            ).fetchone()[0],
            1,
        )

    def test_existing_begin_retry_is_reconciled_even_if_user_was_disabled(self):
        repository = self.repository()
        session_id = "8b1d2f77-8a62-41ea-98d4-1d1faea56ad1"
        started_at_utc = "2026-11-22T03:04:05.123456Z"
        self.assertTrue(repository.begin_session(session_id, 1, started_at_utc))
        self.connection.execute("UPDATE users SET active=0 WHERE id=1")
        self.connection.commit()

        self.assertFalse(repository.begin_session(session_id, 1, started_at_utc))
        with self.assertRaises(UserNotEligibleError):
            repository.begin_session(
                "9b1d2f77-8a62-41ea-98d4-1d1faea56ad1",
                1,
                started_at_utc,
            )

    def test_get_session_confirms_exact_state_after_an_ambiguous_begin_response(self):
        repository = self.repository()
        session_id = "1b1d2f77-8a62-41ea-98d4-1d1faea56ad1"
        started_at_utc = "2026-11-22T03:04:05.123456Z"

        self.assertIsNone(repository.get_session(session_id))
        repository.begin_session(session_id, 1, started_at_utc)
        running = repository.get_session(session_id)
        self.assertEqual(running.session_id, session_id)
        self.assertEqual(running.user_id, 1)
        self.assertEqual(running.started_at_utc, started_at_utc)
        self.assertEqual(running.status.value, "running")

        repository.finish_session(
            session_id,
            "2026-11-22T03:04:06.123456Z",
            0,
            0.0,
            "sensor_fault",
        )
        terminal = repository.get_session(session_id)
        self.assertEqual(terminal.status.value, "interrupted")
        self.assertIsNone(repository.get_session("2b1d2f77-8a62-41ea-98d4-1d1faea56ad1"))

    def test_begin_rejects_inactive_or_missing_user_without_creating_a_session(self):
        repository = self.repository()

        for session_id, user_id in (
            ("5b1d2f77-8a62-41ea-98d4-1d1faea56ad1", 2),
            ("6b1d2f77-8a62-41ea-98d4-1d1faea56ad1", 999),
        ):
            with self.subTest(user_id=user_id), self.assertRaises(UserNotEligibleError):
                repository.begin_session(
                    session_id, user_id, "2026-11-22T03:04:05.123456Z"
                )

        self.assertEqual(
            self.connection.execute("SELECT COUNT(*) FROM dispense_sessions").fetchone()[0],
            0,
        )

    def test_begin_rejects_reused_uuid_with_different_user_or_start_time(self):
        repository = self.repository()
        session_id = "7b1d2f77-8a62-41ea-98d4-1d1faea56ad1"
        started_at_utc = "2026-11-22T03:04:05.123456Z"
        repository.begin_session(session_id, 1, started_at_utc)

        with self.assertRaises(SessionConflictError):
            repository.begin_session(session_id, 3, started_at_utc)
        with self.assertRaises(SessionConflictError):
            repository.begin_session(session_id, 1, "2026-11-22T03:04:06.123456Z")

        self.assertEqual(
            self.connection.execute("SELECT COUNT(*) FROM dispense_sessions").fetchone()[0],
            1,
        )

    def test_finish_level_reached_is_idempotent_and_keeps_one_session(self):
        repository = self.repository()
        session_id = "8b1d2f77-8a62-41ea-98d4-1d1faea56ad1"
        repository.begin_session(session_id, 1, "2026-11-22T03:04:05.123456Z")
        values = (
            session_id,
            "2026-11-22T03:05:05.123456Z",
            45,
            350.0,
            "level_reached",
        )

        repository.finish_session(*values)
        repository.finish_session(*values)

        row = self.connection.execute(
            "SELECT status, ended_at_utc, pulses, volume_ml, stop_reason "
            "FROM dispense_sessions WHERE session_id=?",
            (session_id,),
        ).fetchone()
        self.assertEqual(
            tuple(row),
            ("completed", values[1], values[2], values[3], values[4]),
        )
        self.assertFalse(
            repository.begin_session(session_id, 1, "2026-11-22T03:04:05.123456Z")
        )
        self.assertEqual(
            self.connection.execute(
                "SELECT COUNT(*) FROM dispense_sessions WHERE session_id=?", (session_id,)
            ).fetchone()[0],
            1,
        )

    def test_finish_rejects_changed_result_after_session_is_terminal(self):
        repository = self.repository()
        session_id = "9b1d2f77-8a62-41ea-98d4-1d1faea56ad1"
        repository.begin_session(session_id, 1, "2026-11-22T03:04:05.123456Z")
        base_values = {
            "ended_at_utc": "2026-11-22T03:05:05.123456Z",
            "pulses": 45,
            "volume_ml": 350.0,
            "stop_reason": "level_reached",
        }
        repository.finish_session(session_id, **base_values)

        changed_values = (
            {**base_values, "pulses": 46},
            {**base_values, "volume_ml": 351.0},
            {**base_values, "stop_reason": "cup_removed"},
        )
        for values in changed_values:
            with self.subTest(values=values), self.assertRaises(SessionConflictError):
                repository.finish_session(session_id, **values)

        self.assertEqual(
            self.connection.execute(
                "SELECT COUNT(*) FROM dispense_sessions WHERE session_id=?", (session_id,)
            ).fetchone()[0],
            1,
        )

    def test_finish_preserves_unknown_volume_and_interrupted_faults(self):
        repository = self.repository()
        cases = (
            (
                "ab1d2f77-8a62-41ea-98d4-1d1faea56ad1",
                "cup_removed",
                12,
                48.0,
                "interrupted",
            ),
            (
                "bb1d2f77-8a62-41ea-98d4-1d1faea56ad1",
                "flow_sensor_fault",
                0,
                None,
                "interrupted",
            ),
            (
                "cb1d2f77-8a62-41ea-98d4-1d1faea56ad1",
                "level_reached",
                15,
                None,
                "completed",
            ),
        )

        for session_id, reason, pulses, volume_ml, status in cases:
            repository.begin_session(session_id, 1, "2026-11-22T03:04:05.123456Z")
            repository.finish_session(
                session_id,
                ended_at_utc="2026-11-22T03:05:05.123456Z",
                pulses=pulses,
                volume_ml=volume_ml,
                stop_reason=reason,
            )
            repository.finish_session(
                session_id,
                ended_at_utc="2026-11-22T03:05:05.123456Z",
                pulses=pulses,
                volume_ml=volume_ml,
                stop_reason=reason,
            )

            row = self.connection.execute(
                "SELECT status, volume_ml, stop_reason FROM dispense_sessions "
                "WHERE session_id=?",
                (session_id,),
            ).fetchone()
            self.assertEqual(tuple(row), (status, volume_ml, reason))

        fault_rows = self.connection.execute(
            "SELECT fault_code, session_id FROM fault_events ORDER BY id"
        ).fetchall()
        self.assertEqual(
            [tuple(row) for row in fault_rows],
            [("flow_sensor_fault", "bb1d2f77-8a62-41ea-98d4-1d1faea56ad1")],
        )

    def test_finish_validates_payload_and_rejects_missing_session(self):
        repository = self.repository()
        session_id = "db1d2f77-8a62-41ea-98d4-1d1faea56ad1"
        repository.begin_session(session_id, 1, "2026-11-22T03:04:05.123456Z")
        valid = {
            "ended_at_utc": "2026-11-22T03:05:05.123456Z",
            "pulses": 45,
            "volume_ml": 350.0,
            "stop_reason": "level_reached",
        }

        for overrides in (
            {"pulses": -1},
            {"pulses": True},
            {"volume_ml": -0.1},
            {"volume_ml": float("inf")},
            {"volume_ml": float("nan")},
            {"stop_reason": "not_a_stop_reason"},
            {"ended_at_utc": "2026-11-22T03:04:04.123456Z"},
        ):
            with self.subTest(overrides=overrides), self.assertRaises((TypeError, ValueError)):
                repository.finish_session(session_id, **{**valid, **overrides})

        with self.assertRaises(LookupError):
            repository.finish_session(
                "eb1d2f77-8a62-41ea-98d4-1d1faea56ad1",
                **valid,
            )

    def test_recovery_marks_running_sessions_interrupted_with_unknown_volume_once(self):
        repository = self.repository()
        session_ids = (
            "ec1d2f77-8a62-41ea-98d4-1d1faea56ad1",
            "fc1d2f77-8a62-41ea-98d4-1d1faea56ad1",
        )
        for session_id in session_ids:
            repository.begin_session(session_id, 1, "2026-11-22T03:04:05.123456Z")
        self.connection.executemany(
            "UPDATE dispense_sessions SET pulses=? WHERE session_id=?",
            ((7, session_ids[0]), (11, session_ids[1])),
        )
        self.connection.commit()

        recovered_at_utc = "2026-11-22T03:06:05.123456Z"
        self.assertEqual(repository.recover_incomplete_sessions(recovered_at_utc), 2)
        self.assertEqual(repository.recover_incomplete_sessions(recovered_at_utc), 0)

        rows = self.connection.execute(
            "SELECT session_id, status, ended_at_utc, pulses, volume_ml, stop_reason "
            "FROM dispense_sessions ORDER BY session_id"
        ).fetchall()
        self.assertEqual(
            [tuple(row) for row in rows],
            [
                (session_ids[0], "interrupted", recovered_at_utc, 7, None, "restart"),
                (session_ids[1], "interrupted", recovered_at_utc, 11, None, "restart"),
            ],
        )
        fault_rows = self.connection.execute(
            "SELECT fault_code, session_id FROM fault_events ORDER BY session_id"
        ).fetchall()
        self.assertEqual(
            [tuple(row) for row in fault_rows],
            [("restart", session_ids[0]), ("restart", session_ids[1])],
        )

    def test_recovery_rolls_back_all_sessions_if_later_fault_insert_fails(self):
        repository = self.repository()
        session_ids = (
            "0d1d2f77-8a62-41ea-98d4-1d1faea56ad1",
            "1d1d2f77-8a62-41ea-98d4-1d1faea56ad2",
        )
        for session_id in session_ids:
            repository.begin_session(session_id, 1, "2026-11-22T03:04:05.123456Z")
        self.connection.execute(
            "CREATE TRIGGER reject_second_restart_fault "
            "BEFORE INSERT ON fault_events "
            "WHEN (SELECT COUNT(*) FROM fault_events WHERE fault_code='restart') >= 1 "
            "BEGIN SELECT RAISE(ABORT, 'injected second recovery failure'); END"
        )
        self.connection.commit()

        with self.assertRaisesRegex(sqlite3.IntegrityError, "second recovery failure"):
            repository.recover_incomplete_sessions("2026-11-22T03:06:05.123456Z")

        rows = self.connection.execute(
            "SELECT status, ended_at_utc, volume_ml, stop_reason "
            "FROM dispense_sessions ORDER BY session_id"
        ).fetchall()
        self.assertEqual(
            [tuple(row) for row in rows],
            [("running", None, None, None), ("running", None, None, None)],
        )
        self.assertEqual(
            self.connection.execute(
                "SELECT COUNT(*) FROM fault_events WHERE fault_code='restart'"
            ).fetchone()[0],
            0,
        )

        self.connection.execute("DROP TRIGGER reject_second_restart_fault")
        self.connection.commit()
        self.assertEqual(
            repository.recover_incomplete_sessions("2026-11-22T03:06:05.123456Z"),
            2,
        )

    def test_recovery_leaves_terminal_sessions_unchanged(self):
        repository = self.repository()
        terminal_id = "2d1d2f77-8a62-41ea-98d4-1d1faea56ad3"
        running_id = "3d1d2f77-8a62-41ea-98d4-1d1faea56ad4"
        started_at_utc = "2026-11-22T03:04:05.123456Z"
        repository.begin_session(terminal_id, 1, started_at_utc)
        repository.finish_session(
            terminal_id,
            ended_at_utc="2026-11-22T03:05:05.123456Z",
            pulses=21,
            volume_ml=120.0,
            stop_reason="level_reached",
        )
        repository.begin_session(running_id, 3, started_at_utc)

        self.assertEqual(
            repository.recover_incomplete_sessions("2026-11-22T03:06:05.123456Z"), 1
        )

        terminal = self.connection.execute(
            "SELECT status, ended_at_utc, pulses, volume_ml, stop_reason "
            "FROM dispense_sessions WHERE session_id=?",
            (terminal_id,),
        ).fetchone()
        self.assertEqual(
            tuple(terminal),
            ("completed", "2026-11-22T03:05:05.123456Z", 21, 120.0, "level_reached"),
        )
        running = self.connection.execute(
            "SELECT status, ended_at_utc, volume_ml, stop_reason "
            "FROM dispense_sessions WHERE session_id=?",
            (running_id,),
        ).fetchone()
        self.assertEqual(
            tuple(running),
            ("interrupted", "2026-11-22T03:06:05.123456Z", None, "restart"),
        )
        faults = self.connection.execute(
            "SELECT fault_code, session_id FROM fault_events"
        ).fetchall()
        self.assertEqual([tuple(row) for row in faults], [("restart", running_id)])

    def test_begin_fails_promptly_when_another_connection_holds_write_lock(self):
        repository = self.repository(busy_timeout_ms=50)
        lock_connection = sqlite3.connect(self.database_path, timeout=0)
        lock_connection.execute("BEGIN IMMEDIATE")
        try:
            self.assertEqual(
                self.connection.execute("PRAGMA busy_timeout").fetchone()[0], 50
            )
            with self.assertRaisesRegex(sqlite3.OperationalError, "locked"):
                repository.begin_session(
                    "0c2d2f77-8a62-41ea-98d4-1d1faea56ad1",
                    1,
                    "2026-11-22T03:04:05.123456Z",
                )
        finally:
            lock_connection.rollback()
            lock_connection.close()

        self.assertEqual(
            self.connection.execute("SELECT COUNT(*) FROM dispense_sessions").fetchone()[0],
            0,
        )

    def test_failed_finish_transaction_leaves_session_running_for_safe_retry(self):
        repository = self.repository()
        session_id = "1c2d2f77-8a62-41ea-98d4-1d1faea56ad1"
        repository.begin_session(session_id, 1, "2026-11-22T03:04:05.123456Z")
        self.connection.execute(
            "CREATE TRIGGER reject_fault_insert BEFORE INSERT ON fault_events "
            "BEGIN SELECT RAISE(ABORT, 'injected fault log failure'); END"
        )
        self.connection.commit()
        values = {
            "ended_at_utc": "2026-11-22T03:05:05.123456Z",
            "pulses": 0,
            "volume_ml": None,
            "stop_reason": "no_flow",
        }

        with self.assertRaisesRegex(sqlite3.IntegrityError, "injected fault log failure"):
            repository.finish_session(session_id, **values)

        row = self.connection.execute(
            "SELECT status, ended_at_utc, volume_ml FROM dispense_sessions "
            "WHERE session_id=?",
            (session_id,),
        ).fetchone()
        self.assertEqual(tuple(row), ("running", None, None))
        self.assertEqual(
            self.connection.execute("SELECT COUNT(*) FROM fault_events").fetchone()[0], 0
        )

        self.connection.execute("DROP TRIGGER reject_fault_insert")
        self.connection.commit()
        repository.finish_session(session_id, **values)
        self.assertEqual(
            self.connection.execute(
                "SELECT status FROM dispense_sessions WHERE session_id=?", (session_id,)
            ).fetchone()[0],
            "interrupted",
        )
        self.assertEqual(
            self.connection.execute("SELECT COUNT(*) FROM fault_events").fetchone()[0], 1
        )


if __name__ == "__main__":
    unittest.main()
