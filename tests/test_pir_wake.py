import unittest
import sys
from types import ModuleType
from unittest.mock import patch

from raspberry_pi.recognition.pir_wake import (
    NoFaceTimeout,
    PirInput,
    PirWakeTimer,
)


class NoFaceTimeoutTests(unittest.TestCase):
    def test_times_out_after_seconds_without_face_from_first_frame(self):
        timeout = NoFaceTimeout(5)

        self.assertFalse(timeout.observe(0, 10.0))
        self.assertFalse(timeout.observe(0, 14.9))
        self.assertTrue(timeout.observe(0, 15.0))

    def test_any_detected_face_restarts_the_clock(self):
        timeout = NoFaceTimeout(5)

        self.assertFalse(timeout.observe(0, 0.0))
        self.assertFalse(timeout.observe(1, 4.0))
        self.assertFalse(timeout.observe(2, 6.0))
        self.assertFalse(timeout.observe(0, 10.9))
        self.assertTrue(timeout.observe(0, 11.0))

    def test_rejects_non_positive_or_non_finite_timeout(self):
        for value in (0, -1, float("inf"), float("nan")):
            with self.assertRaises(ValueError):
                NoFaceTimeout(value)


class PirWakeTimerTests(unittest.TestCase):
    def test_armed_mode_ignores_existing_high_until_low_is_stable(self):
        timer = PirWakeTimer(hold_seconds=30, arm_low_seconds=3)

        self.assertFalse(timer.update(True, 0.0))
        self.assertFalse(timer.update(False, 1.0))
        self.assertFalse(timer.update(True, 2.0))
        self.assertFalse(timer.update(False, 3.0))
        self.assertFalse(timer.update(False, 5.9))
        self.assertFalse(timer.update(False, 6.0))
        self.assertTrue(timer.update(True, 6.1))

    def test_one_second_arm_accepts_measured_retrigger_gap(self):
        # Measured on the mounted PIR: ~123 s high, then only ~2.6 s low
        # before it re-triggers. A 1 s arm must catch that gap, and the
        # residual high must not wake the camera.
        timer = PirWakeTimer(hold_seconds=30, arm_low_seconds=1)

        self.assertFalse(timer.update(True, 0.0))
        self.assertFalse(timer.update(True, 60.0))
        self.assertFalse(timer.update(False, 123.0))
        self.assertFalse(timer.update(False, 124.0))
        self.assertTrue(timer.update(True, 125.6))

    def test_three_second_arm_misses_measured_retrigger_gap(self):
        timer = PirWakeTimer(hold_seconds=30, arm_low_seconds=3)

        self.assertFalse(timer.update(True, 0.0))
        self.assertFalse(timer.update(False, 123.0))
        self.assertFalse(timer.update(False, 125.5))
        self.assertFalse(timer.update(True, 125.6))

    def test_waits_for_motion_then_stays_active_until_thirty_seconds_after_low(self):
        timer = PirWakeTimer(hold_seconds=30)

        self.assertFalse(timer.update(False, 0.0))
        self.assertTrue(timer.update(True, 1.0))
        self.assertTrue(timer.update(True, 10.0))
        self.assertTrue(timer.update(False, 20.0))
        self.assertTrue(timer.update(False, 49.9))
        self.assertFalse(timer.update(False, 50.0))

    def test_new_motion_cancels_pending_shutdown(self):
        timer = PirWakeTimer(hold_seconds=30)

        self.assertTrue(timer.update(True, 1.0))
        self.assertTrue(timer.update(False, 2.0))
        self.assertTrue(timer.update(True, 29.0))
        self.assertTrue(timer.update(False, 30.0))
        self.assertTrue(timer.update(False, 59.9))
        self.assertFalse(timer.update(False, 60.0))

    def test_rejects_invalid_hold_time(self):
        with self.assertRaises(ValueError):
            PirWakeTimer(hold_seconds=0)


class PirInputTests(unittest.TestCase):
    def test_reads_active_high_gpio_and_closes_device(self):
        class FakeDevice:
            value = 0
            closed = False

            def close(self):
                self.closed = True

        device = FakeDevice()
        calls = []
        fake_gpiozero = ModuleType("gpiozero")

        def make_device(pin, *, pull_up):
            calls.append((pin, pull_up))
            return device

        fake_gpiozero.DigitalInputDevice = make_device
        with patch.dict(sys.modules, {"gpiozero": fake_gpiozero}):
            sensor = PirInput(27)
            self.assertFalse(sensor.read_pir_motion())
            device.value = 1
            self.assertTrue(sensor.read_pir_motion())
            sensor.close()

        self.assertEqual(calls, [(27, False)])
        self.assertTrue(device.closed)


if __name__ == "__main__":
    unittest.main()
