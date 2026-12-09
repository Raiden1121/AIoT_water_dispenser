import sys
import unittest
from types import ModuleType
from unittest.mock import patch

from raspberry_pi.recognition.flow_pulse import FlowPulseCounter


class FlowPulseCounterTests(unittest.TestCase):
    def test_counts_rising_callbacks_and_closes_gpio(self):
        class FakeDevice:
            when_activated = None
            closed = False

            def close(self):
                self.closed = True

        device = FakeDevice()
        calls = []
        fake_gpiozero = ModuleType("gpiozero")

        def make_device(gpio, *, pull_up, active_state, bounce_time):
            calls.append((gpio, pull_up, active_state, bounce_time))
            return device

        fake_gpiozero.DigitalInputDevice = make_device
        with patch.dict(sys.modules, {"gpiozero": fake_gpiozero}):
            counter = FlowPulseCounter(5)
            self.assertEqual(counter.total_pulses(), 0)
            device.when_activated()
            device.when_activated()
            self.assertEqual(counter.total_pulses(), 2)
            counter.close()

        self.assertEqual(calls, [(5, None, True, None)])
        self.assertTrue(device.closed)
        with self.assertRaises(RuntimeError):
            counter.total_pulses()

    def test_rejects_invalid_gpio_before_device_open(self):
        for gpio in (-1, 28, True, 5.0):
            with self.subTest(gpio=gpio), self.assertRaises(ValueError):
                FlowPulseCounter(gpio)


if __name__ == "__main__":
    unittest.main()
