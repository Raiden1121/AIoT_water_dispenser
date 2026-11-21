import io
import sqlite3
import sys
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from unittest.mock import patch

import numpy as np


RECOGNITION_DIR = Path(__file__).resolve().parents[1] / "raspberry_pi" / "recognition"
sys.path.insert(0, str(RECOGNITION_DIR))

from face_photo_utils import serialize_feature

try:
    import live_recognize
except ModuleNotFoundError:
    live_recognize = None


class LiveRecognitionTests(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(live_recognize, "live_recognize.py has not been implemented")

    def test_classifies_clear_top_match(self):
        name, score = live_recognize.classify_scores(
            {"Raiden": 0.82, "Chris": 0.61, "Maoz": 0.48}, threshold=0.50
        )

        self.assertEqual(name, "Raiden")
        self.assertAlmostEqual(score, 0.82)

    def test_rejects_below_threshold_and_ambiguous_matches(self):
        self.assertEqual(
            live_recognize.classify_scores({"Chris": 0.49}, threshold=0.50)[0],
            "Unknown",
        )
        self.assertEqual(
            live_recognize.classify_scores(
                {"Raiden": 0.82, "Maoz": 0.79}, threshold=0.50
            )[0],
            "Unknown",
        )

    def test_smoother_requires_repeated_confirmation(self):
        smoother = live_recognize.RecognitionSmoother(history_size=5, min_votes=2)

        self.assertEqual(smoother.observe("Raiden", 0.82), "Unknown")
        self.assertEqual(smoother.observe("Raiden", 0.81), "Raiden")

    def test_face_histories_follow_boxes_when_detection_order_changes(self):
        tracker = live_recognize.FaceTracker()
        left, right = tracker.update([(10, 10, 80, 80), (210, 10, 80, 80)])
        left_id, right_id = left.id, right.id
        left.smoother.observe("Raiden", 0.82)
        left.smoother.observe("Raiden", 0.81)
        right.smoother.observe("Chris", 0.79)
        right.smoother.observe("Chris", 0.80)

        moved_right, moved_left = tracker.update(
            [(215, 12, 80, 80), (12, 12, 80, 80)]
        )

        self.assertEqual((moved_left.id, moved_right.id), (left_id, right_id))
        self.assertEqual((moved_left.smoother.name, moved_right.smoother.name), ("Raiden", "Chris"))

    def test_no_detections_produce_no_visible_face_tracks(self):
        tracker = live_recognize.FaceTracker()
        tracker.update([(10, 10, 80, 80)])

        self.assertEqual(tracker.update([]), [])

    def test_loads_the_existing_embedding_schema_without_creating_a_database(self):
        feature = np.linspace(-1, 1, 128, dtype=np.float32).reshape(1, -1)
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "faces.sqlite3"
            with sqlite3.connect(database) as connection:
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
                    INSERT INTO people(id, name) VALUES (1, 'Raiden');
                    """
                )
                connection.execute(
                    "INSERT INTO face_embeddings(person_id, source_name, embedding) VALUES (?, ?, ?)",
                    (1, "sample.jpg", serialize_feature(feature)),
                )

            registered = live_recognize.load_registered_features(database)

            self.assertEqual(list(registered), ["Raiden"])
            np.testing.assert_allclose(registered["Raiden"][0], feature)

    def test_missing_database_is_reported_without_creating_a_file(self):
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "missing.sqlite3"

            with self.assertRaises(FileNotFoundError):
                live_recognize.load_registered_features(database)

            self.assertFalse(database.exists())

    def test_camera_read_failure_exits_nonzero_and_releases_camera(self):
        class FakeDetector:
            def setScoreThreshold(self, _threshold):
                pass

        class FakeCamera:
            released = False

            def read(self):
                return False, None

            def release(self):
                self.released = True

        detector = FakeDetector()
        camera = FakeCamera()
        error_output = io.StringIO()
        with (
            patch.object(live_recognize, "load_registered_features", return_value={"Raiden": [np.zeros((1, 128), dtype=np.float32)]}),
            patch.object(live_recognize, "load_models", return_value=(detector, object())),
            patch.object(live_recognize, "open_camera", return_value=(camera, "Test Camera")),
            patch.object(live_recognize.cv2, "namedWindow"),
            patch.object(live_recognize.cv2, "destroyAllWindows"),
            redirect_stderr(error_output),
        ):
            result = live_recognize.main(["--camera", "0"])

        self.assertEqual(result, 1)
        self.assertTrue(camera.released)
        self.assertIn("無法從攝影機讀取影格", error_output.getvalue())


if __name__ == "__main__":
    unittest.main()
