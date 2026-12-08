import io
import itertools
import signal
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

    def test_pir_mode_rejects_invalid_hold_time(self):
        error_output = io.StringIO()
        with redirect_stderr(error_output), self.assertRaises(SystemExit):
            live_recognize.parse_args(["--pir-gpio", "27", "--pir-hold-seconds", "0"])
        self.assertIn("PIR 保持時間必須大於 0", error_output.getvalue())

    def test_pir_mode_rejects_invalid_recognized_hold_time(self):
        error_output = io.StringIO()
        with redirect_stderr(error_output), self.assertRaises(SystemExit):
            live_recognize.parse_args(
                ["--pir-gpio", "27", "--recognized-hold-seconds", "0"]
            )
        self.assertIn("辨識保持時間必須大於 0", error_output.getvalue())

    def test_known_face_handoff_stops_camera_even_when_pir_stays_high(self):
        face = np.array([[10, 10, 80, 80] + [0] * 11], dtype=np.float32)

        class FakeDetector:
            def setScoreThreshold(self, _threshold):
                pass

            def setInputSize(self, _size):
                pass

            def detect(self, _frame):
                return None, face

        class FakeCamera:
            def __init__(self):
                self.reads = 0
                self.released = False

            def read(self):
                self.reads += 1
                if self.reads > 20:
                    raise AssertionError("相機未在辨識成功後關閉")
                return True, np.zeros((240, 320, 3), dtype=np.uint8)

            def release(self):
                self.released = True

        class FakePir:
            closed = False

            def read_pir_motion(self):
                return True

            def close(self):
                self.closed = True

        class FakeLcd:
            closed = False

            def __init__(self):
                self.statuses = []
                self.standby_count = 0

            def show_standby(self):
                self.standby_count += 1

            def show_blank(self, status):
                self.statuses.append(status)

            def show(self, _frame, _faces, status):
                self.statuses.append(status)

            def close(self):
                self.closed = True

        camera, pir, lcd = FakeCamera(), FakePir(), FakeLcd()
        handoffs, observations = [], []
        registered = {
            7: live_recognize.RegisteredPerson(
                7, "Ada", (np.zeros((1, 128), dtype=np.float32),)
            )
        }
        clock = itertools.count()
        with (
            patch.object(live_recognize, "load_registered_people", return_value=registered),
            patch.object(live_recognize, "load_models", return_value=(FakeDetector(), object())),
            patch.object(live_recognize, "LcdDisplay", return_value=lcd),
            patch.object(live_recognize, "PirInput", return_value=pir),
            patch.object(live_recognize, "open_camera", return_value=(camera, "Test Camera")) as open_camera,
            patch.object(live_recognize, "extract_face_feature", return_value=np.zeros((1, 128), dtype=np.float32)),
            patch.object(live_recognize, "score_person_feature", return_value={7: 0.90}),
            patch.object(live_recognize.time, "monotonic", side_effect=lambda: next(clock)),
            patch.object(live_recognize.time, "sleep", side_effect=KeyboardInterrupt),
        ):
            result = live_recognize.main(
                ["--camera-backend", "picamera2", "--lcd", "--pir-gpio", "27",
                 "--recognition-interval", "1", "--recognized-hold-seconds", "5"],
                observation_sink=observations.append,
                handoff_sink=handoffs.append,
            )

        self.assertEqual(result, 0)
        self.assertEqual(len(handoffs), 1)
        self.assertEqual(handoffs[0].person_id, 7)
        self.assertTrue(camera.released)
        self.assertEqual(open_camera.call_count, 1)
        self.assertIn("Waiting for water stop", lcd.statuses)
        self.assertGreaterEqual(lcd.standby_count, 1)
        self.assertEqual(observations[-1].status, live_recognize.IdentityStatus.NO_FACE)
        self.assertTrue(pir.closed)
        self.assertTrue(lcd.closed)

    def test_transient_camera_read_failure_restarts_known_face_hold(self):
        face = np.array([[10, 10, 80, 80] + [0] * 11], dtype=np.float32)

        class FakeDetector:
            def setScoreThreshold(self, _threshold):
                pass

            def setInputSize(self, _size):
                pass

            def detect(self, _frame):
                return None, face

        class FakeCamera:
            reads = 0
            released = False

            def read(self):
                self.reads += 1
                now[0] = float(self.reads)
                if self.reads > 15:
                    raise AssertionError("辨識計時未完成")
                if self.reads == 3:
                    return False, None
                return True, np.zeros((240, 320, 3), dtype=np.uint8)

            def release(self):
                self.released = True

        class FakePir:
            closed = False

            def read_pir_motion(self):
                return True

            def close(self):
                self.closed = True

        class FakeLcd:
            def show_standby(self):
                pass

            def show_blank(self, _status):
                pass

            def show(self, _frame, _faces, _status):
                pass

            def close(self):
                pass

        now = [0.0]
        camera = FakeCamera()
        handoffs = []
        registered = {
            7: live_recognize.RegisteredPerson(
                7, "Ada", (np.zeros((1, 128), dtype=np.float32),)
            )
        }
        with (
            patch.object(live_recognize, "load_registered_people", return_value=registered),
            patch.object(live_recognize, "load_models", return_value=(FakeDetector(), object())),
            patch.object(live_recognize, "LcdDisplay", return_value=FakeLcd()),
            patch.object(live_recognize, "PirInput", return_value=FakePir()),
            patch.object(live_recognize, "open_camera", return_value=(camera, "Test Camera")),
            patch.object(live_recognize, "extract_face_feature", return_value=np.zeros((1, 128), dtype=np.float32)),
            patch.object(live_recognize, "score_person_feature", return_value={7: 0.90}),
            patch.object(live_recognize.time, "monotonic", side_effect=lambda: now[0]),
            patch.object(live_recognize.time, "sleep", side_effect=KeyboardInterrupt),
        ):
            result = live_recognize.main(
                ["--camera-backend", "picamera2", "--lcd", "--pir-gpio", "27",
                 "--recognition-interval", "1", "--recognized-hold-seconds", "5"],
                handoff_sink=handoffs.append,
            )

        self.assertEqual(result, 0)
        self.assertEqual(len(handoffs), 1)
        self.assertGreaterEqual(handoffs[0].observed_monotonic, 10.0)
        self.assertTrue(camera.released)

    def test_early_resume_is_ignored_but_resume_while_waiting_reopens_camera(self):
        face = np.array([[10, 10, 80, 80] + [0] * 11], dtype=np.float32)

        class FakeDetector:
            def setScoreThreshold(self, _threshold):
                pass

            def setInputSize(self, _size):
                pass

            def detect(self, _frame):
                return None, face

        class FakeCamera:
            def __init__(self):
                self.reads = 0
                self.released = False

            def read(self):
                self.reads += 1
                if self.reads == 1 and handlers:
                    handlers[0](signal.SIGUSR1, None)
                if self.reads > 20:
                    raise AssertionError("未進入等待出水狀態")
                return True, np.zeros((240, 320, 3), dtype=np.uint8)

            def release(self):
                self.released = True

        class FakePir:
            closed = False

            def read_pir_motion(self):
                return True

            def close(self):
                self.closed = True

        class FakeLcd:
            closed = False

            def __init__(self):
                self.statuses = []
                self.standby_count = 0

            def show_standby(self):
                self.standby_count += 1

            def show_blank(self, status):
                self.statuses.append(status)

            def show(self, _frame, _faces, _status):
                pass

            def close(self):
                self.closed = True

        cameras = [FakeCamera(), FakeCamera()]
        pir, lcd = FakePir(), FakeLcd()
        handlers = []
        sleep_calls = []
        clock = itertools.count()

        def register_handler(_signal_number, handler):
            handlers.append(handler)
            return signal.SIG_DFL

        def resume_once(_seconds):
            sleep_calls.append(1)
            if len(sleep_calls) > 1:
                raise KeyboardInterrupt
            self.assertTrue(handlers)
            handlers[0](signal.SIGUSR1, None)

        class GateWithSignalDuringResume(live_recognize.RecognitionHandoffGate):
            def resume_after_dispense(self):
                handlers[0](signal.SIGUSR1, None)
                return super().resume_after_dispense()

        registered = {
            7: live_recognize.RegisteredPerson(
                7, "Ada", (np.zeros((1, 128), dtype=np.float32),)
            )
        }
        with (
            patch.object(live_recognize, "load_registered_people", return_value=registered),
            patch.object(live_recognize, "load_models", return_value=(FakeDetector(), object())),
            patch.object(live_recognize, "LcdDisplay", return_value=lcd),
            patch.object(live_recognize, "PirInput", return_value=pir),
            patch.object(live_recognize, "RecognitionHandoffGate", GateWithSignalDuringResume),
            patch.object(live_recognize, "open_camera", side_effect=[
                (cameras[0], "Camera 1"), (cameras[1], "Camera 2")
            ]) as open_camera,
            patch.object(live_recognize, "extract_face_feature", return_value=np.zeros((1, 128), dtype=np.float32)),
            patch.object(live_recognize, "score_person_feature", return_value={7: 0.90}),
            patch.object(live_recognize.time, "monotonic", side_effect=lambda: next(clock)),
            patch.object(live_recognize.time, "sleep", side_effect=resume_once),
            patch("signal.signal", side_effect=register_handler),
        ):
            result = live_recognize.main(
                ["--camera-backend", "picamera2", "--lcd", "--pir-gpio", "27",
                 "--recognition-interval", "1", "--recognized-hold-seconds", "5"]
            )

        self.assertEqual(result, 0)
        self.assertEqual(len(sleep_calls), 2)
        self.assertEqual(open_camera.call_count, 2)
        self.assertTrue(all(camera.released for camera in cameras))
        self.assertIn("Waiting for water stop", lcd.statuses)
        self.assertEqual(lcd.standby_count, 2)
        self.assertTrue(pir.closed)
        self.assertTrue(lcd.closed)

    def test_pir_idle_does_not_open_camera(self):
        class FakeDetector:
            def setScoreThreshold(self, _threshold):
                pass

        class FakePir:
            closed = False

            def __init__(self, _gpio):
                pass

            def read_pir_motion(self):
                return False

            def close(self):
                self.closed = True

        class FakeLcd:
            def __init__(self):
                self.statuses = []
                self.standby_count = 0
                self.closed = False

            def show_standby(self):
                self.standby_count += 1

            def show_blank(self, status):
                self.statuses.append(status)

            def close(self):
                self.closed = True

        lcd = FakeLcd()
        pir = FakePir(27)
        with (
            patch.object(live_recognize, "load_registered_people", return_value={}),
            patch.object(live_recognize, "load_models", return_value=(FakeDetector(), object())),
            patch.object(live_recognize, "LcdDisplay", return_value=lcd),
            patch.object(live_recognize, "PirInput", return_value=pir, create=True),
            patch.object(live_recognize, "open_camera") as open_camera,
            patch.object(live_recognize.time, "sleep", side_effect=KeyboardInterrupt),
        ):
            result = live_recognize.main(
                ["--camera-backend", "picamera2", "--lcd", "--pir-gpio", "27"]
            )

        self.assertEqual(result, 0)
        open_camera.assert_not_called()
        self.assertEqual(lcd.standby_count, 1)
        self.assertNotIn("Waiting for motion", lcd.statuses)
        self.assertTrue(pir.closed)
        self.assertTrue(lcd.closed)

    def test_missing_standby_asset_closes_pir_and_lcd_without_opening_camera(self):
        class FakeDetector:
            def setScoreThreshold(self, _threshold):
                pass

        class FakePir:
            closed = False

            def read_pir_motion(self):
                return False

            def close(self):
                self.closed = True

        class FakeLcd:
            closed = False

            def show_standby(self):
                raise FileNotFoundError("missing standby.png")

            def close(self):
                self.closed = True

        pir, lcd = FakePir(), FakeLcd()
        with (
            patch.object(live_recognize, "load_registered_people", return_value={}),
            patch.object(live_recognize, "load_models", return_value=(FakeDetector(), object())),
            patch.object(live_recognize, "LcdDisplay", return_value=lcd),
            patch.object(live_recognize, "PirInput", return_value=pir),
            patch.object(live_recognize, "open_camera") as open_camera,
            redirect_stderr(io.StringIO()) as errors,
        ):
            result = live_recognize.main(
                ["--camera-backend", "picamera2", "--lcd", "--pir-gpio", "27"]
            )

        self.assertEqual(result, 1)
        self.assertIn("missing standby.png", errors.getvalue())
        open_camera.assert_not_called()
        self.assertTrue(pir.closed)
        self.assertTrue(lcd.closed)

    def test_pir_failure_clears_known_identity_and_releases_camera(self):
        face = np.array([[10, 10, 80, 80] + [0] * 11], dtype=np.float32)

        class FakeDetector:
            def setScoreThreshold(self, _threshold):
                pass

            def setInputSize(self, _size):
                pass

            def detect(self, _frame):
                return None, face

        class FakeCamera:
            released = False

            def read(self):
                return True, np.zeros((240, 320, 3), dtype=np.uint8)

            def release(self):
                self.released = True

        class FakePir:
            closed = False

            def __init__(self):
                self.reads = 0

            def read_pir_motion(self):
                self.reads += 1
                if self.reads == 1:
                    return True
                raise RuntimeError("GPIO unavailable")

            def close(self):
                self.closed = True

        class FakeLcd:
            closed = False

            def show_standby(self):
                pass

            def show_blank(self, _status):
                pass

            def show(self, _frame, _overlays, _status):
                pass

            def close(self):
                self.closed = True

        camera = FakeCamera()
        pir = FakePir()
        lcd = FakeLcd()
        observations = []
        registered = {
            7: live_recognize.RegisteredPerson(
                7, "Ada", (np.zeros((1, 128), dtype=np.float32),)
            )
        }
        with (
            patch.object(live_recognize, "load_registered_people", return_value=registered),
            patch.object(live_recognize, "load_models", return_value=(FakeDetector(), object())),
            patch.object(live_recognize, "LcdDisplay", return_value=lcd),
            patch.object(live_recognize, "PirInput", return_value=pir),
            patch.object(live_recognize, "open_camera", return_value=(camera, "Test Camera")),
            patch.object(live_recognize, "extract_face_feature", return_value=np.zeros((1, 128), dtype=np.float32)),
            patch.object(live_recognize, "score_person_feature", return_value={7: 0.90}),
            redirect_stderr(io.StringIO()),
        ):
            result = live_recognize.main(
                ["--camera-backend", "picamera2", "--lcd", "--pir-gpio", "27"],
                observation_sink=observations.append,
            )

        self.assertEqual(result, 1)
        self.assertEqual(observations[0].status, live_recognize.IdentityStatus.KNOWN)
        self.assertEqual(observations[-1].status, live_recognize.IdentityStatus.CAMERA_ERROR)
        self.assertTrue(camera.released)
        self.assertTrue(pir.closed)
        self.assertTrue(lcd.closed)

    def test_pir_timeout_releases_camera_and_new_motion_reopens_it(self):
        class FakeDetector:
            def setScoreThreshold(self, _threshold):
                pass

            def setInputSize(self, _size):
                pass

            def detect(self, _frame):
                return None, None

        class FakeCamera:
            released = False

            def read(self):
                return True, np.zeros((240, 320, 3), dtype=np.uint8)

            def release(self):
                self.released = True

        class FakePir:
            closed = False

            def __init__(self):
                self.readings = iter([True, False, False, True])

            def read_pir_motion(self):
                try:
                    return next(self.readings)
                except StopIteration:
                    raise KeyboardInterrupt from None

            def close(self):
                self.closed = True

        class FakeLcd:
            closed = False

            def __init__(self):
                self.blank_statuses = []
                self.standby_count = 0

            def show_standby(self):
                self.standby_count += 1

            def show_blank(self, status):
                self.blank_statuses.append(status)

            def show(self, _frame, _overlays, _status):
                pass

            def close(self):
                self.closed = True

        cameras = [FakeCamera(), FakeCamera()]
        pir = FakePir()
        lcd = FakeLcd()
        clock = iter(range(0, 1000, 10))

        with (
            patch.object(live_recognize, "load_registered_people", return_value={}),
            patch.object(live_recognize, "load_models", return_value=(FakeDetector(), object())),
            patch.object(live_recognize, "LcdDisplay", return_value=lcd),
            patch.object(live_recognize, "PirInput", return_value=pir),
            patch.object(live_recognize, "open_camera", side_effect=[
                (cameras[0], "Test Camera"), (cameras[1], "Test Camera")
            ]) as open_camera,
            patch.object(live_recognize.time, "monotonic", side_effect=lambda: next(clock)),
            patch.object(live_recognize.time, "sleep"),
        ):
            result = live_recognize.main(
                ["--camera-backend", "picamera2", "--lcd", "--pir-gpio", "27",
                 "--pir-hold-seconds", "15"]
            )

        self.assertEqual(result, 0)
        self.assertEqual(open_camera.call_count, 2)
        self.assertTrue(all(camera.released for camera in cameras))
        self.assertGreaterEqual(lcd.standby_count, 2)
        self.assertNotIn("Waiting for motion", lcd.blank_statuses)
        self.assertTrue(pir.closed)
        self.assertTrue(lcd.closed)

    def test_pir_release_failure_clears_identity_and_closes_other_resources(self):
        face = np.array([[10, 10, 80, 80] + [0] * 11], dtype=np.float32)

        class FakeDetector:
            def setScoreThreshold(self, _threshold):
                pass

            def setInputSize(self, _size):
                pass

            def detect(self, _frame):
                return None, face

        class FakeCamera:
            releases = 0

            def read(self):
                return True, np.zeros((240, 320, 3), dtype=np.uint8)

            def release(self):
                self.releases += 1
                raise OSError("stop failed")

        class FakePir:
            closed = False

            def __init__(self):
                self.readings = iter([True, False, False])

            def read_pir_motion(self):
                return next(self.readings)

            def close(self):
                self.closed = True

        class FakeLcd:
            closed = False

            def show_standby(self):
                pass

            def show_blank(self, _status):
                pass

            def show(self, _frame, _overlays, _status):
                pass

            def close(self):
                self.closed = True

        camera = FakeCamera()
        pir = FakePir()
        lcd = FakeLcd()
        observations = []
        clock = iter(range(0, 1000, 10))
        registered = {
            7: live_recognize.RegisteredPerson(
                7, "Ada", (np.zeros((1, 128), dtype=np.float32),)
            )
        }
        with (
            patch.object(live_recognize, "load_registered_people", return_value=registered),
            patch.object(live_recognize, "load_models", return_value=(FakeDetector(), object())),
            patch.object(live_recognize, "LcdDisplay", return_value=lcd),
            patch.object(live_recognize, "PirInput", return_value=pir),
            patch.object(live_recognize, "open_camera", return_value=(camera, "Test Camera")),
            patch.object(live_recognize, "extract_face_feature", return_value=np.zeros((1, 128), dtype=np.float32)),
            patch.object(live_recognize, "score_person_feature", return_value={7: 0.90}),
            patch.object(live_recognize.time, "monotonic", side_effect=lambda: next(clock)),
            patch.object(live_recognize.time, "sleep"),
            redirect_stderr(io.StringIO()),
        ):
            result = live_recognize.main(
                ["--camera-backend", "picamera2", "--lcd", "--pir-gpio", "27",
                 "--pir-hold-seconds", "1"],
                observation_sink=observations.append,
            )

        self.assertEqual(result, 1)
        self.assertEqual(observations[0].status, live_recognize.IdentityStatus.KNOWN)
        self.assertEqual(observations[-1].status, live_recognize.IdentityStatus.CAMERA_ERROR)
        self.assertEqual(camera.releases, 1)
        self.assertTrue(pir.closed)
        self.assertTrue(lcd.closed)

    def test_pir_gui_can_quit_while_camera_is_idle(self):
        class FakeDetector:
            def setScoreThreshold(self, _threshold):
                pass

        class FakePir:
            closed = False

            def read_pir_motion(self):
                return False

            def close(self):
                self.closed = True

        pir = FakePir()
        with (
            patch.object(live_recognize, "load_registered_people", return_value={}),
            patch.object(live_recognize, "load_models", return_value=(FakeDetector(), object())),
            patch.object(live_recognize, "PirInput", return_value=pir),
            patch.object(live_recognize, "open_camera") as open_camera,
            patch.object(live_recognize.cv2, "namedWindow"),
            patch.object(live_recognize.cv2, "destroyAllWindows"),
            patch.object(live_recognize.cv2, "waitKey", return_value=ord("q")),
            patch.object(live_recognize.time, "sleep", side_effect=AssertionError("idle blocked")),
        ):
            result = live_recognize.main(["--pir-gpio", "27"])

        self.assertEqual(result, 0)
        open_camera.assert_not_called()
        self.assertTrue(pir.closed)

    def test_picamera_release_closes_device_when_stop_raises(self):
        class FakePiCamera:
            closed = False

            def stop(self):
                raise OSError("stop failed")

            def close(self):
                self.closed = True

        device = FakePiCamera()
        source = live_recognize.Picamera2Source.__new__(live_recognize.Picamera2Source)
        source._camera = device
        source._started = True

        with self.assertRaises(OSError):
            source.release()

        self.assertTrue(device.closed)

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

    def test_lcd_mode_accepts_usb_and_conflicts_with_headless(self):
        args = live_recognize.parse_args(["--lcd", "--camera-backend", "opencv"])
        self.assertTrue(args.lcd)
        with self.assertRaises(SystemExit):
            live_recognize.parse_args(["--lcd", "--camera-backend", "picamera2", "--headless"])

        args = live_recognize.parse_args(["--lcd", "--camera-backend", "picamera2"])
        self.assertTrue(args.lcd)

    def test_usb_camera_device_path_is_exclusive_and_opencv_only(self):
        path = "/dev/v4l/by-id/usb-Generic_USB2.0_PC_CAMERA-video-index0"
        args = live_recognize.parse_args(["--lcd", "--camera-device", path])
        self.assertEqual(args.camera_device, path)
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            live_recognize.parse_args(["--camera", "0", "--camera-device", path])
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            live_recognize.parse_args(["--camera-backend", "picamera2", "--camera-device", path])

    def test_open_camera_uses_v4l2_for_usb_device_path(self):
        class FakeCapture:
            def isOpened(self):
                return True

            def set(self, *_args):
                return True

        path = "/dev/v4l/by-id/usb-Generic_USB2.0_PC_CAMERA-video-index0"
        with patch.object(live_recognize.cv2, "VideoCapture", return_value=FakeCapture()) as capture:
            camera, camera_name = live_recognize.open_camera(path, 640, 480)
        self.assertIsInstance(camera, FakeCapture)
        self.assertEqual(camera_name, "Camera " + path)
        capture.assert_called_once_with(path, live_recognize.cv2.CAP_V4L2)

    def test_usb_orientation_changes_pixels_before_recognition(self):
        frame = np.repeat(np.arange(6, dtype=np.uint8).reshape(2, 3, 1), 3, axis=2)
        np.testing.assert_array_equal(
            live_recognize.orient_frame(frame, "opencv")[:, :, 0], [[0, 1, 2], [3, 4, 5]]
        )
        np.testing.assert_array_equal(
            live_recognize.orient_frame(frame, "opencv", usb_rotate=90)[:, :, 0],
            [[3, 0], [4, 1], [5, 2]],
        )
        np.testing.assert_array_equal(
            live_recognize.orient_frame(frame, "opencv", usb_mirror=True)[:, :, 0],
            [[2, 1, 0], [5, 4, 3]],
        )
        np.testing.assert_array_equal(
            live_recognize.orient_frame(frame, "picamera2")[:, :, 0],
            [[0, 3], [1, 4], [2, 5]],
        )

    def test_usb_lcd_detector_and_overlay_share_upright_coordinates(self):
        face = np.array([[0, 0, 2, 1] + [0] * 11], dtype=np.float32)
        frame = np.zeros((2, 3, 3), dtype=np.uint8)
        frame[0, 0] = (10, 20, 30)

        class FakeDetector:
            def setScoreThreshold(self, _threshold):
                pass

            def setInputSize(self, _size):
                pass

            def detect(self, observed):
                self.frame = observed.copy()
                return None, face

        class FakeCamera:
            def __init__(self):
                self.reads = 0

            def read(self):
                self.reads += 1
                if self.reads > 1:
                    raise KeyboardInterrupt
                return True, frame.copy()

            def release(self):
                pass

        class FakeLcd:
            def show(self, observed, overlays, _status, *, preserve_aspect=False):
                self.frame = observed.copy()
                self.overlays = list(overlays)
                self.preserve_aspect = preserve_aspect

            def show_blank(self, _status):
                pass

            def close(self):
                pass

        detector, lcd = FakeDetector(), FakeLcd()
        with (
            patch.object(live_recognize, "load_registered_people", return_value={}),
            patch.object(live_recognize, "load_models", return_value=(detector, object())),
            patch.object(live_recognize, "open_camera", return_value=(FakeCamera(), "USB")),
            patch.object(live_recognize, "LcdDisplay", return_value=lcd),
            patch.object(live_recognize, "extract_face_feature", return_value=np.zeros((1, 128), dtype=np.float32)),
            patch.object(live_recognize, "score_person_feature", return_value={}),
        ):
            result = live_recognize.main(["--camera-backend", "opencv", "--lcd", "--usb-mirror"])
        self.assertEqual(result, 0)
        np.testing.assert_array_equal(detector.frame, lcd.frame)
        self.assertEqual(detector.frame[0, 2].tolist(), [10, 20, 30])
        self.assertEqual(lcd.overlays[0].box, (0.0, 0.0, 2.0, 1.0))
        self.assertTrue(lcd.preserve_aspect)

    def test_lcd_mode_orients_before_detection_and_clears_stale_name(self):
        face = np.array([[20, 30, 80, 80] + [0] * 11], dtype=np.float32)

        class FakeDetector:
            def __init__(self):
                self.results = iter([face, face, None, np.concatenate([face, face]), face])
                self.frames = []

            def setScoreThreshold(self, _threshold):
                pass

            def setInputSize(self, _size):
                pass

            def detect(self, frame):
                self.frames.append(frame.copy())
                return None, next(self.results)

        class FakeRecognizer:
            def match(self, _probe, _sample, _mode):
                return 0.90

        class FakeCamera:
            released = False

            def __init__(self):
                self.frames_remaining = 5
                self.frame = np.zeros((240, 320, 3), dtype=np.uint8)
                self.frame[0, 0] = (10, 20, 30)

            def read(self):
                if self.frames_remaining == 0:
                    raise KeyboardInterrupt
                self.frames_remaining -= 1
                return True, self.frame.copy()

            def release(self):
                self.released = True

        class FakeLcd:
            closed = False

            def __init__(self):
                self.shows = []

            def show(self, frame, faces, status):
                self.shows.append((frame.copy(), list(faces), status))

            def show_blank(self, status):
                self.shows.append((None, [], status))

            def close(self):
                self.closed = True

        detector, camera, lcd = FakeDetector(), FakeCamera(), FakeLcd()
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
            patch.object(live_recognize, "LcdDisplay", return_value=lcd),
            patch.object(live_recognize.cv2, "namedWindow") as named_window,
            patch.object(live_recognize.cv2, "imshow") as imshow,
        ):
            result = live_recognize.main(
                ["--lcd", "--camera-backend", "picamera2", "--recognition-interval", "1"]
            )

        self.assertEqual(result, 0)
        self.assertTrue(camera.released)
        self.assertTrue(lcd.closed)
        self.assertEqual(detector.frames[0].shape, (320, 240, 3))
        self.assertEqual(detector.frames[0][0, 0].tolist(), [10, 20, 30])
        self.assertEqual([show[2] for show in lcd.shows],
                         ["Unknown", "Ada", "No face", "Multiple faces", "Unknown", "Stopped"])
        self.assertEqual([face.name for face in lcd.shows[1][1]], ["Ada"])
        self.assertEqual(lcd.shows[2][1], [])
        self.assertEqual(lcd.shows[3][1], [])
        named_window.assert_not_called()
        imshow.assert_not_called()

    def test_lcd_camera_error_clears_screen_and_releases_resources(self):
        class FakeCamera:
            released = False

            def read(self):
                raise RuntimeError("camera disconnected")

            def release(self):
                self.released = True

        class FakeLcd:
            closed = False
            blank_status = None

            def show_blank(self, status):
                self.blank_status = status

            def close(self):
                self.closed = True

        detector = type("Detector", (), {"setScoreThreshold": lambda self, _: None})()
        camera, lcd = FakeCamera(), FakeLcd()
        observations = []
        with (
            patch.object(live_recognize, "load_registered_people", return_value={
                1: live_recognize.RegisteredPerson(
                    1, "Ada", (np.zeros((1, 128), dtype=np.float32),)
                )
            }),
            patch.object(live_recognize, "load_models", return_value=(detector, object())),
            patch.object(live_recognize, "open_camera", return_value=(camera, "Test Camera")),
            patch.object(live_recognize, "LcdDisplay", return_value=lcd),
            redirect_stderr(io.StringIO()),
        ):
            result = live_recognize.main(
                ["--lcd", "--camera-backend", "picamera2"], observation_sink=observations.append
            )

        self.assertEqual(result, 1)
        self.assertEqual(lcd.blank_status, "Camera error")
        self.assertEqual([item.status for item in observations], [live_recognize.IdentityStatus.CAMERA_ERROR])
        self.assertTrue(camera.released)
        self.assertTrue(lcd.closed)

    def test_lcd_write_failure_reports_lcd_error_and_releases_camera(self):
        class FakeDetector:
            def setScoreThreshold(self, _threshold):
                pass

            def setInputSize(self, _size):
                pass

            def detect(self, _frame):
                return None, None

        class FakeCamera:
            released = False

            def read(self):
                return True, np.zeros((240, 320, 3), dtype=np.uint8)

            def release(self):
                self.released = True

        class FakeLcd:
            closed = False

            def show(self, *_args):
                raise OSError("write failed")

            def close(self):
                self.closed = True

        camera, lcd = FakeCamera(), FakeLcd()
        errors = io.StringIO()
        observations = []
        with (
            patch.object(live_recognize, "load_registered_people", return_value={
                1: live_recognize.RegisteredPerson(
                    1, "Ada", (np.zeros((1, 128), dtype=np.float32),)
                )
            }),
            patch.object(live_recognize, "load_models", return_value=(FakeDetector(), object())),
            patch.object(live_recognize, "open_camera", return_value=(camera, "Test Camera")),
            patch.object(live_recognize, "LcdDisplay", return_value=lcd),
            redirect_stderr(errors),
        ):
            result = live_recognize.main(
                ["--lcd", "--camera-backend", "picamera2"],
                observation_sink=observations.append,
            )

        self.assertEqual(result, 1)
        self.assertIn("LCD 更新失敗", errors.getvalue())
        self.assertTrue(camera.released)
        self.assertTrue(lcd.closed)
        self.assertEqual(observations[-1].status, live_recognize.IdentityStatus.CAMERA_ERROR)


if __name__ == "__main__":
    unittest.main()
