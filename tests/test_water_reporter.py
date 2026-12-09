import sys
import tempfile
import unittest
from pathlib import Path


RECOGNITION_DIR = Path(__file__).resolve().parents[1] / "raspberry_pi" / "recognition"
sys.path.insert(0, str(RECOGNITION_DIR))

from water_reporter import FlowRecordSession, WaterRecordReporter, WaterReportConfig


def sample_record(session_id="cup-1"):
    return {
        "session_id": session_id,
        "face_person_id": 7,
        "volume_ml": 262.4,
        "pulses": 1210,
        "started_at": "2026-12-08T15:45:00.000Z",
        "ended_at": "2026-12-08T15:45:40.000Z",
        "stop_reason": "completed",
        "measurement_status": "estimated",
    }


class WaterReporterTests(unittest.TestCase):
    def test_config_can_disable_upload_for_calibration(self):
        with tempfile.TemporaryDirectory() as directory:
            config = Path(directory) / "report.toml"
            config.write_text('[water_report]\nmode = "off"\n')
            self.assertEqual(WaterReportConfig.from_toml(config).mode, "off")

    def test_normal_config_requires_loopback_and_private_token_file(self):
        with tempfile.TemporaryDirectory() as directory:
            config = Path(directory) / "report.toml"
            token = Path(directory) / "token"
            queue = Path(directory) / "queue.sqlite3"
            token.write_text("secret")
            config.write_text(
                '[water_report]\nmode = "normal"\n'
                'api_url = "http://127.0.0.1:3001/api/water-records"\n'
                f'token_file = "{token}"\noutbox_path = "{queue}"\n'
            )
            parsed = WaterReportConfig.from_toml(config)
            self.assertEqual(parsed.mode, "normal")
            self.assertEqual(parsed.token_file, token)
            config.write_text(config.read_text().replace("127.0.0.1", "example.com"))
            with self.assertRaises(ValueError):
                WaterReportConfig.from_toml(config)

    def test_flow_record_uses_baseline_and_first_last_pulse_times(self):
        session = FlowRecordSession("cup-1", 7, 100, "estimated")
        self.assertIsNone(session.finish(0, "completed"))
        self.assertTrue(session.observe(125, "2026-12-08T15:45:00.000Z"))
        self.assertFalse(session.observe(125, "2026-12-08T15:45:01.000Z"))
        self.assertTrue(session.observe(1310, "2026-12-08T15:45:40.000Z"))
        self.assertEqual(session.finish(262.4, "completed"), sample_record())

    def test_queue_survives_reopen_and_reuses_same_session_id_on_retry(self):
        with tempfile.TemporaryDirectory() as directory:
            db_path = Path(directory) / "queue.sqlite3"
            first = WaterRecordReporter(db_path, "http://127.0.0.1:3001/api/water-records", "token",
                                        post_func=lambda *_: 503, now_fn=lambda: 100.0)
            first.enqueue(sample_record())
            self.assertEqual(first.run_once(), ("cup-1", "retry"))
            self.assertEqual(first.pending_count(), 1)

            sent = []
            def post(_url, _token, payload):
                sent.append(payload)
                return 201
            second = WaterRecordReporter(db_path, "http://127.0.0.1:3001/api/water-records", "token",
                                         post_func=post, now_fn=lambda: 200.0)
            self.assertEqual(second.run_once(), ("cup-1", "delivered"))
            self.assertEqual(sent, [sample_record()])
            self.assertEqual(second.pending_count(), 0)
            self.assertIsNone(second.run_once())

    def test_duplicate_session_with_different_payload_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            reporter = WaterRecordReporter(Path(directory) / "queue.sqlite3", "http://127.0.0.1:3001/api/water-records", "token")
            reporter.enqueue(sample_record())
            reporter.enqueue(sample_record())
            with self.assertRaises(ValueError):
                reporter.enqueue({**sample_record(), "volume_ml": 999.0})
            self.assertEqual(reporter.pending_count(), 1)

    def test_non_retryable_response_is_kept_for_review(self):
        with tempfile.TemporaryDirectory() as directory:
            reporter = WaterRecordReporter(Path(directory) / "queue.sqlite3", "http://127.0.0.1:3001/api/water-records", "token",
                                           post_func=lambda *_: 401, now_fn=lambda: 100.0)
            reporter.enqueue(sample_record())
            self.assertEqual(reporter.run_once(), ("cup-1", "rejected"))
            self.assertEqual(reporter.pending_count(), 0)
            self.assertEqual(reporter.status("cup-1"), "rejected")

    def test_interrupted_active_session_is_reported_once_without_fabricating_volume(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "queue.sqlite3"
            first = WaterRecordReporter(path, "http://127.0.0.1:3001/api/water-records", "token")
            first.mark_active("unfinished-1")
            second = WaterRecordReporter(path, "http://127.0.0.1:3001/api/water-records", "token")
            self.assertEqual(second.recover_interrupted(), ["unfinished-1"])
            self.assertEqual(second.recover_interrupted(), [])
            self.assertEqual(second.pending_count(), 0)

    def test_queued_session_is_not_mislabeled_interrupted_after_restart(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "queue.sqlite3"
            first = WaterRecordReporter(path, "http://127.0.0.1:3001/api/water-records", "token")
            first.mark_active("cup-1")
            first.enqueue(sample_record())
            second = WaterRecordReporter(path, "http://127.0.0.1:3001/api/water-records", "token")
            self.assertEqual(second.recover_interrupted(), [])
            self.assertEqual(second.pending_count(), 1)


if __name__ == "__main__":
    unittest.main()
