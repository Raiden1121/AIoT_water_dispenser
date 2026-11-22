import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

import numpy as np

from raspberry_pi.recognition.face_store import (
    RegisteredPerson,
    load_registered_people,
    registered_person_exists,
)
from raspberry_pi.recognition.identity import (
    IdentityStatus,
    classify_person_scores,
    make_identity_observation,
)
from raspberry_pi.recognition.live_recognize import match_person_feature, score_person_feature


def create_face_database(path: Path) -> dict[int, np.ndarray]:
    features = {
        7: np.linspace(-1, 1, 128, dtype=np.float32).reshape(1, -1),
        19: np.linspace(1, -1, 128, dtype=np.float32).reshape(1, -1),
    }
    with closing(sqlite3.connect(path)) as connection:
        with connection:
            connection.executescript(
                """
                CREATE TABLE people (id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE);
                CREATE TABLE face_embeddings (
                    id INTEGER PRIMARY KEY,
                    person_id INTEGER NOT NULL,
                    source_name TEXT NOT NULL,
                    embedding BLOB NOT NULL,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );
                INSERT INTO people(id, name) VALUES (7, 'Ada'), (19, 'Lin');
                """
            )
            for person_id, feature in features.items():
                connection.execute(
                    "INSERT INTO face_embeddings(person_id, source_name, embedding) VALUES (?, ?, ?)",
                    (person_id, "sample.jpg", np.asarray(feature, dtype="<f4").reshape(-1).tobytes()),
                )
    return features


class FaceStoreTests(unittest.TestCase):
    def test_person_without_a_face_embedding_is_not_considered_registered(self):
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "faces.sqlite3"
            create_face_database(database)
            with closing(sqlite3.connect(database)) as connection:
                connection.execute("INSERT INTO people(id, name) VALUES (23, 'No Vector')")
                connection.commit()

            self.assertFalse(registered_person_exists(database, 23))

    def test_person_existence_check_is_read_only_and_does_not_deserialize_vectors(self):
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "faces.sqlite3"
            with closing(sqlite3.connect(database)) as connection:
                connection.execute(
                    "CREATE TABLE people (id INTEGER PRIMARY KEY, name TEXT NOT NULL)"
                )
                connection.execute(
                    "CREATE TABLE face_embeddings (id INTEGER PRIMARY KEY, person_id INTEGER NOT NULL, embedding BLOB NOT NULL)"
                )
                connection.execute("INSERT INTO people(id, name) VALUES (7, 'Ada')")
                connection.execute(
                    "INSERT INTO face_embeddings(person_id, embedding) VALUES (7, X'0102')"
                )
                connection.commit()
                before = connection.execute(
                    "SELECT type, name, sql FROM sqlite_master ORDER BY type, name"
                ).fetchall()

            self.assertTrue(registered_person_exists(database, 7))
            self.assertFalse(registered_person_exists(database, 19))

            with closing(sqlite3.connect(database)) as connection:
                after = connection.execute(
                    "SELECT type, name, sql FROM sqlite_master ORDER BY type, name"
                ).fetchall()
            self.assertEqual(after, before)

    def test_person_existence_check_rejects_missing_database_and_invalid_id(self):
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "missing.sqlite3"
            with self.assertRaises(FileNotFoundError):
                registered_person_exists(database, 7)
            self.assertFalse(database.exists())

            valid_database = Path(directory) / "faces.sqlite3"
            create_face_database(valid_database)
            for person_id in (0, -1, True, "7"):
                with self.subTest(person_id=person_id), self.assertRaises(ValueError):
                    registered_person_exists(valid_database, person_id)

    def test_loads_stable_person_ids_and_features_read_only(self):
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "faces.sqlite3"
            expected_features = create_face_database(database)
            with closing(sqlite3.connect(database)) as connection:
                before = (
                    connection.execute(
                        "SELECT type, name, sql FROM sqlite_master ORDER BY type, name"
                    ).fetchall(),
                    connection.execute("SELECT COUNT(*) FROM people").fetchone()[0],
                    connection.execute("SELECT COUNT(*) FROM face_embeddings").fetchone()[0],
                    connection.execute("PRAGMA user_version").fetchone()[0],
                )

            people = load_registered_people(database)

            self.assertEqual(set(people), {7, 19})
            self.assertEqual(people[7].person_id, 7)
            self.assertEqual(people[7].name, "Ada")
            self.assertEqual(people[19].name, "Lin")
            np.testing.assert_array_equal(people[7].features[0], expected_features[7])
            np.testing.assert_array_equal(people[19].features[0], expected_features[19])
            with closing(sqlite3.connect(database)) as connection:
                after = (
                    connection.execute(
                        "SELECT type, name, sql FROM sqlite_master ORDER BY type, name"
                    ).fetchall(),
                    connection.execute("SELECT COUNT(*) FROM people").fetchone()[0],
                    connection.execute("SELECT COUNT(*) FROM face_embeddings").fetchone()[0],
                    connection.execute("PRAGMA user_version").fetchone()[0],
                )
            self.assertEqual(after, before)

    def test_missing_database_is_not_created(self):
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "missing.sqlite3"

            with self.assertRaises(FileNotFoundError):
                load_registered_people(database)

            self.assertFalse(database.exists())

    def test_invalid_embedding_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "faces.sqlite3"
            with closing(sqlite3.connect(database)) as connection:
                with connection:
                    connection.executescript(
                        """
                        CREATE TABLE people (id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE);
                        CREATE TABLE face_embeddings (
                            id INTEGER PRIMARY KEY, person_id INTEGER NOT NULL,
                            source_name TEXT NOT NULL, embedding BLOB NOT NULL
                        );
                        INSERT INTO people(id, name) VALUES (1, 'Ada');
                        INSERT INTO face_embeddings(person_id, source_name, embedding)
                        VALUES (1, 'bad.jpg', X'0102');
                        """
                    )

            with self.assertRaisesRegex(ValueError, "特徵格式異常"):
                load_registered_people(database)


class IdentityContractTests(unittest.TestCase):
    def test_sface_scores_remain_grouped_by_stable_person_id(self):
        class FakeRecognizer:
            def match(self, _probe, sample, _mode):
                return float(sample[0, 0])

        registered = {
            8: RegisteredPerson(
                person_id=8,
                name="Ada",
                features=(
                    np.full((1, 128), 0.82, dtype=np.float32),
                    np.full((1, 128), 0.84, dtype=np.float32),
                ),
            ),
            22: RegisteredPerson(
                person_id=22,
                name="Lin",
                features=(np.full((1, 128), 0.60, dtype=np.float32),),
            ),
        }

        scores = score_person_feature(
            np.zeros((1, 128), dtype=np.float32), registered, FakeRecognizer()
        )

        self.assertEqual(set(scores), {8, 22})
        self.assertAlmostEqual(scores[8], 0.84)
        self.assertAlmostEqual(scores[22], 0.60)
        person_id, confidence = classify_person_scores(scores)
        self.assertEqual(person_id, 8)
        self.assertAlmostEqual(confidence, 0.84)
        matched_id, matched_score = match_person_feature(
            np.zeros((1, 128), dtype=np.float32), registered, FakeRecognizer(), threshold=0.50
        )
        self.assertEqual(matched_id, 8)
        self.assertAlmostEqual(matched_score, 0.84)

    def test_classifies_by_person_id_and_rejects_weak_or_ambiguous_scores(self):
        self.assertEqual(classify_person_scores({1: 0.82, 2: 0.60}), (1, 0.82))
        self.assertEqual(classify_person_scores({1: 0.82, 2: 0.79}), (None, 0.82))
        self.assertEqual(classify_person_scores({1: 0.49}), (None, 0.49))
        self.assertEqual(classify_person_scores({1: float("nan")}), (None, None))
        self.assertEqual(classify_person_scores({}), (None, None))

    def test_observation_contains_id_only_for_one_known_face(self):
        known = make_identity_observation({12: 0.86}, face_count=1, observed_monotonic=15.25)
        self.assertEqual(known.person_id, 12)
        self.assertEqual(known.status, IdentityStatus.KNOWN)
        self.assertEqual(known.observed_monotonic, 15.25)
        self.assertEqual(known.confidence, 0.86)

        multiple = make_identity_observation(
            {12: 0.99}, face_count=2, observed_monotonic=15.50
        )
        no_face = make_identity_observation({}, face_count=0, observed_monotonic=15.75)
        unknown = make_identity_observation(
            {12: 0.30}, face_count=1, observed_monotonic=16.0
        )
        self.assertEqual(multiple.status, IdentityStatus.MULTIPLE_FACES)
        self.assertEqual(no_face.status, IdentityStatus.NO_FACE)
        self.assertEqual(unknown.status, IdentityStatus.UNKNOWN)
        self.assertIsNone(multiple.person_id)
        self.assertIsNone(no_face.person_id)
        self.assertIsNone(unknown.person_id)

    def test_observation_rejects_invalid_counts_and_timestamps(self):
        with self.assertRaises(ValueError):
            make_identity_observation({}, face_count=-1, observed_monotonic=1.0)
        with self.assertRaises(ValueError):
            make_identity_observation({}, face_count=0, observed_monotonic=float("nan"))


if __name__ == "__main__":
    unittest.main()
