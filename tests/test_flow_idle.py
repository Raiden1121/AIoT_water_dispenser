import math
import sys
import unittest
from pathlib import Path


RECOGNITION_DIR = Path(__file__).resolve().parents[1] / "raspberry_pi" / "recognition"
sys.path.insert(0, str(RECOGNITION_DIR))

from flow_idle import FlowIdleTimer
from flow_measurement import FlowMeasurementError


class FlowIdleTimerTests(unittest.TestCase):
    def test_no_pulses_expires_at_sixty_seconds(self):
        timer = FlowIdleTimer(start_pulses=10, started_at=5.0)

        self.assertFalse(timer.observe(10, 64.9))
        self.assertTrue(timer.observe(10, 65.0))

    def test_new_pulse_resets_deadline_even_at_old_deadline(self):
        timer = FlowIdleTimer(start_pulses=10, started_at=5.0)

        self.assertFalse(timer.observe(11, 65.0))
        self.assertFalse(timer.observe(11, 124.9))
        self.assertTrue(timer.observe(11, 125.0))

    def test_unchanged_count_does_not_reset_deadline(self):
        timer = FlowIdleTimer(start_pulses=0, started_at=0.0)

        self.assertFalse(timer.observe(0, 30.0))
        self.assertFalse(timer.observe(0, 59.9))
        self.assertTrue(timer.observe(0, 60.0))

    def test_rejects_invalid_count_and_clock(self):
        for bad_count in (True, -1, 4, 5.5):
            with self.subTest(count=bad_count), self.assertRaises(FlowMeasurementError):
                FlowIdleTimer(5, 0.0).observe(bad_count, 1.0)
        for bad_time in (float("nan"), float("inf"), -1.0):
            with self.subTest(time=bad_time), self.assertRaises(FlowMeasurementError):
                FlowIdleTimer(5, 0.0).observe(5, bad_time)

    def test_rejects_invalid_initial_values_and_timeout(self):
        for args in ((-1, 0.0, 60.0), (0, math.nan, 60.0), (0, 0.0, 0.0)):
            with self.subTest(args=args), self.assertRaises(FlowMeasurementError):
                FlowIdleTimer(*args)
