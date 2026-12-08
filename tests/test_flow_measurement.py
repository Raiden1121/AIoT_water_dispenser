import tempfile
import unittest
from pathlib import Path

from raspberry_pi.recognition.flow_measurement import FlowConfig, FlowMeasurementError, FlowSession


class FlowConfigTests(unittest.TestCase):
    def test_loads_calibrated_device_values(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "flow.toml"
            path.write_text("[flow]\ngpio = 5\ncalibration_confirmed = true\npulses_per_liter = 527.5\n")
            config = FlowConfig.from_toml(path)
        self.assertEqual(config.gpio, 5)
        self.assertEqual(config.pulses_per_liter, 527.5)

    def test_rejects_missing_unconfirmed_and_invalid_settings(self):
        cases = (
            "[flow]\ngpio = 5\npulses_per_liter = 527.5\n",
            "[flow]\ngpio = 5\ncalibration_confirmed = false\npulses_per_liter = 527.5\n",
            "[flow]\ngpio = 5\ncalibration_confirmed = true\npulses_per_liter = 0\n",
            "[flow]\ngpio = true\ncalibration_confirmed = true\npulses_per_liter = 527.5\n",
            "[flow]\ngpio = -1\ncalibration_confirmed = true\npulses_per_liter = 527.5\n",
        )
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "flow.toml"
            for content in cases:
                with self.subTest(content=content):
                    path.write_text(content)
                    with self.assertRaises((ValueError, FlowMeasurementError)):
                        FlowConfig.from_toml(path)
            path.unlink()
            with self.assertRaises(FileNotFoundError):
                FlowConfig.from_toml(path)


class FlowSessionTests(unittest.TestCase):
    def test_baseline_and_repeated_pulses(self):
        session = FlowSession(start_pulses=100, pulses_per_liter=500)
        self.assertEqual(session.volume_ml(100), 0)
        self.assertEqual(session.volume_ml(125), 50)
        self.assertEqual(session.volume_ml(125), 50)

    def test_rejects_rollback_or_invalid_values(self):
        session = FlowSession(start_pulses=100, pulses_per_liter=500)
        self.assertEqual(session.volume_ml(125), 50)
        for total in (99, 124, -1, True, 1.5):
            with self.subTest(total=total), self.assertRaises(FlowMeasurementError):
                session.volume_ml(total)
        for coefficient in (0, -1, float("nan"), float("inf")):
            with self.subTest(coefficient=coefficient), self.assertRaises(FlowMeasurementError):
                FlowSession(start_pulses=0, pulses_per_liter=coefficient)
