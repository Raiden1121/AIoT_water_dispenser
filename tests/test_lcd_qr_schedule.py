import unittest

from raspberry_pi.recognition.lcd_qr_schedule import LcdQrSchedule


class LcdQrScheduleTests(unittest.TestCase):
    def test_summary_last_fifteen_seconds_then_standby_alternates(self):
        schedule = LcdQrSchedule(0.0)
        schedule.enter_summary(7.0)

        self.assertEqual(schedule.screen(7.0), "summary")
        self.assertEqual(schedule.screen(21.999), "summary")
        self.assertEqual(schedule.screen(22.0), "standby_drop")
        self.assertEqual(schedule.screen(31.999), "standby_drop")
        self.assertEqual(schedule.screen(32.0), "standby_qr")
        self.assertEqual(schedule.screen(41.999), "standby_qr")
        self.assertEqual(schedule.screen(42.0), "standby_drop")

    def test_return_from_recognition_restarts_with_drop(self):
        schedule = LcdQrSchedule(0.0)
        self.assertEqual(schedule.screen(12.0), "standby_qr")

        schedule.enter_standby(12.5)

        self.assertEqual(schedule.screen(12.5), "standby_drop")
        self.assertEqual(schedule.screen(22.5), "standby_qr")

    def test_nonfinite_or_backwards_time_is_rejected(self):
        with self.assertRaises(ValueError):
            LcdQrSchedule(float("nan"))
        schedule = LcdQrSchedule(5.0)
        with self.assertRaises(ValueError):
            schedule.screen(4.0)
        with self.assertRaises(ValueError):
            schedule.enter_summary(float("inf"))


if __name__ == "__main__":
    unittest.main()
