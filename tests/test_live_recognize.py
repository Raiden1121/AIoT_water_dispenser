import io
import sqlite3
import sys
import tempfile
import unittest
from contextlib import closing, redirect_stderr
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

    def test_observation_sink_clears_identity_on_no_face_and_multiple_faces(self):
        class FakeDetector:
            def __init__(self):
                self.results = iter(
                    [
                        np.array([[10, 10, 80, 80] + [0] * 11], dtype=np.float32),
                        None,
                        np.array(
                            [
                                [10, 10, 80, 80] + [0] * 11,
                                [210, 10, 80, 80] + [0] * 11,
                            ],
                            dtype=np.float32,
                        ),
                    ]
                )

            def setScoreThreshold(self, _threshold):
                pass

            def setInputSize(self, _size):
                pass

            def detect(self, _frame):
                return None, next(self.results)

        class FakeRecognizer:
            def match(self, _probe, _sample, _mode):
                return 0.90

        class FakeCamera:
            released = False

            def __init__(self):
                self.frames_remaining = 3

            def read(self):
                if self.frames_remaining == 0:
                    return False, None
                self.frames_remaining -= 1
                return True, np.zeros((240, 320, 3), dtype=np.uint8)

            def release(self):
                self.released = True

        detector = FakeDetector()
        camera = FakeCamera()
        observations = []
        registered = {
            7: live_recognize.RegisteredPerson(
                7, "Ada", (np.zeros((1, 128), dtype=np.float32),)
            )
        }
        with (
            patch.object(live_recognize, "load_registered_people", return_value=registered),
            patch.object(live_recognize, "load_models", return_value=(detector, FakeRecognizer())),
            patch.object(live_recognize, "open_camera", return_value=(camera, "Test Camera")),
            patch.object(live_recognize, "extract_face_feature", return_value=np.zeros((1, 128), dtype=np.float32)),
            patch.object(live_recognize, "draw_frame", side_effect=lambda frame, *_args: frame),
            patch.object(live_recognize.cv2, "namedWindow"),
            patch.object(live_recognize.cv2, "destroyAllWindows"),
            patch.object(live_recognize.cv2, "imshow"),
            patch.object(live_recognize.cv2, "waitKey", side_effect=[-1, -1, ord("q")]),
        ):
            result = live_recognize.main(
                ["--recognition-interval", "1"], observation_sink=observations.append
            )

        self.assertEqual(result, 0)
        self.assertTrue(camera.released)
        self.assertEqual(
            [observation.status for observation in observations],
            [
                live_recognize.IdentityStatus.KNOWN,
                live_recognize.IdentityStatus.NO_FACE,
                live_recognize.IdentityStatus.MULTIPLE_FACES,
            ],
        )
        self.assertEqual([observation.person_id for observation in observations], [7, None, None])
        self.assertLessEqual(
            observations[0].observed_monotonic, observations[1].observed_monotonic
        )

    def test_loads_the_existing_embedding_schema_without_creating_a_database(self):
        feature = np.linspace(-1, 1, 128, dtype=np.float32).reshape(1, -1)
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "faces.sqlite3"
            with closing(sqlite3.connect(database)) as connection:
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
            patch.object(
                live_recognize,
                "load_registered_people",
                return_value={
                    1: live_recognize.RegisteredPerson(
                        1, "Raiden", (np.zeros((1, 128), dtype=np.float32),)
                    )
                },
            ),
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
