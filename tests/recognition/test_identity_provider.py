import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from raspberry_pi.api.db import open_app_db
from raspberry_pi.recognition.identity import (
    IdentityObservation,
    IdentityStatus,
    make_identity_observation,
)
from raspberry_pi.recognition.provider import IdentityDecision, IdentityProvider


class IdentityProviderTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.database = Path(self.temporary_directory.name) / "app.sqlite3"
        self.connection = open_app_db(self.database)
        self.connection.executemany(
            """
            INSERT INTO users(username, display_name, password_hash, active, face_person_id)
            VALUES (?, ?, ?, ?, ?)
            """,
            [
                ("ada", "Ada", "hash", 1, 7),
                ("lin", "Lin", "hash", 1, 19),
                ("disabled", "Disabled", "hash", 0, 22),
                ("unbound", "Unbound", "hash", 1, None),
            ],
        )
        self.connection.commit()
        self.connection.close()
        with closing(sqlite3.connect(self.database)) as connection:
            connection.execute("PRAGMA journal_mode=WAL")
        self.provider = IdentityProvider(self.database, max_age_s=1.0)

    def tearDown(self):
        self.temporary_directory.cleanup()

    @staticmethod
    def known(person_id, observed_monotonic):
        return IdentityObservation(
            person_id=person_id,
            face_count=1,
            observed_monotonic=observed_monotonic,
            confidence=0.9,
            status=IdentityStatus.KNOWN,
        )

    def test_active_binding_returns_user_id_and_exact_age_boundary_is_valid(self):
        decision = self.provider.resolve(self.known(7, 9.0), now_monotonic=10.0)

        self.assertEqual(decision.user_id, 1)
        self.assertEqual(decision.reason, "accepted")
        self.assertEqual(decision.observed_monotonic, 9.0)
        self.assertEqual(decision.expires_monotonic, 10.0)

    def test_rejects_missing_unknown_no_face_multiple_and_camera_error(self):
        observations = [
            (None, "missing_observation"),
            (
                make_identity_observation(
                    {7: 0.2}, face_count=1, observed_monotonic=10.0
                ),
                "unknown_identity",
            ),
            (
                make_identity_observation({}, face_count=0, observed_monotonic=10.0),
                "no_face",
            ),
            (
                make_identity_observation(
                    {7: 0.99, 19: 0.70}, face_count=2, observed_monotonic=10.0
                ),
                "multiple_faces",
            ),
            (
                make_identity_observation(
                    {}, face_count=0, observed_monotonic=10.0, camera_error=True
                ),
                "camera_error",
            ),
        ]

        for observation, expected_reason in observations:
            with self.subTest(reason=expected_reason):
                decision = self.provider.resolve(observation, now_monotonic=10.0)
                self.assertIsNone(decision.user_id)
                self.assertEqual(decision.reason, expected_reason)

    def test_rejects_future_and_expired_observations(self):
        future = self.provider.resolve(self.known(7, 10.001), now_monotonic=10.0)
        expired = self.provider.resolve(self.known(7, 8.999), now_monotonic=10.0)

        self.assertIsNone(future.user_id)
        self.assertEqual(future.reason, "future_observation")
        self.assertIsNone(expired.user_id)
        self.assertEqual(expired.reason, "observation_expired")

    def test_unbound_and_disabled_face_ids_are_rejected(self):
        unbound = self.provider.resolve(self.known(41, 10.0), now_monotonic=10.0)
        disabled = self.provider.resolve(self.known(22, 10.0), now_monotonic=10.0)

        self.assertIsNone(unbound.user_id)
        self.assertEqual(unbound.reason, "identity_not_bound")
        self.assertIsNone(disabled.user_id)
        self.assertEqual(disabled.reason, "account_disabled")

    def test_each_frame_is_resolved_independently_without_reusing_previous_user(self):
        ada = self.provider.resolve(self.known(7, 10.0), now_monotonic=10.0)
        lin = self.provider.resolve(self.known(19, 10.1), now_monotonic=10.1)
        no_face = self.provider.resolve(
            make_identity_observation({}, face_count=0, observed_monotonic=10.2),
            now_monotonic=10.2,
        )

        self.assertEqual(ada.user_id, 1)
        self.assertEqual(lin.user_id, 2)
        self.assertIsNone(no_face.user_id)

    def test_disable_committed_by_another_connection_takes_effect_immediately(self):
        with closing(open_app_db(self.database)) as writer:
            writer.execute("UPDATE users SET active=0 WHERE id=1")
            writer.commit()

        decision = self.provider.resolve(self.known(7, 10.0), now_monotonic=10.0)

        self.assertIsNone(decision.user_id)
        self.assertEqual(decision.reason, "account_disabled")

    def test_disable_is_visible_even_when_another_reader_holds_old_wal_snapshot(self):
        reader = sqlite3.connect(self.database)
        try:
            reader.execute("BEGIN")
            self.assertEqual(
                reader.execute("SELECT active FROM users WHERE id=1").fetchone()[0],
                1,
            )
            with closing(open_app_db(self.database)) as writer:
                writer.execute("UPDATE users SET active=0 WHERE id=1")
                writer.commit()

            decision = self.provider.resolve(self.known(7, 10.0), now_monotonic=10.0)
        finally:
            reader.rollback()
            reader.close()

        self.assertIsNone(decision.user_id)
        self.assertEqual(decision.reason, "account_disabled")

    def test_database_errors_fail_closed_without_stale_identity(self):
        with closing(open_app_db(self.database)) as connection:
            connection.execute("DROP TABLE users")
            connection.commit()

        decision = self.provider.resolve(self.known(7, 10.0), now_monotonic=10.0)

        self.assertIsNone(decision.user_id)
        self.assertEqual(decision.reason, "database_unavailable")

    def test_invalid_max_age_and_clock_values_are_rejected(self):
        for value in (0, -1, True, float("nan"), float("inf")):
            with self.subTest(max_age_s=value), self.assertRaises(ValueError):
                IdentityProvider(self.database, max_age_s=value)

        with self.assertRaises(ValueError):
            self.provider.resolve(self.known(7, 1.0), now_monotonic=float("nan"))
        with self.assertRaises(ValueError):
            self.provider.resolve(self.known(7, 1.0), now_monotonic=True)

    def test_boolean_observation_timestamp_is_rejected(self):
        decision = self.provider.resolve(self.known(7, True), now_monotonic=1.0)

        self.assertIsNone(decision.user_id)
        self.assertEqual(decision.reason, "invalid_observation_time")
        with self.assertRaises(ValueError):
            IdentityDecision(None, "no_face", True, 2.0)

    def test_provider_opens_its_own_sqlite_connection_for_each_resolution(self):
        decision = self.provider.resolve(self.known(7, 10.0), now_monotonic=10.0)

        self.assertEqual(decision.user_id, 1)

    def test_ambiguous_duplicate_bindings_fail_closed(self):
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "corrupt.sqlite3"
            with closing(sqlite3.connect(database)) as connection:
                connection.executescript(
                    """
                    CREATE TABLE users (id INTEGER, face_person_id INTEGER, active INTEGER);
                    INSERT INTO users VALUES (1, 7, 1), (2, 7, 1);
                    """
                )
            provider = IdentityProvider(database, max_age_s=1.0)
            decision = provider.resolve(self.known(7, 10.0), now_monotonic=10.0)

        self.assertIsNone(decision.user_id)
        self.assertEqual(decision.reason, "ambiguous_binding")


if __name__ == "__main__":
    unittest.main()
