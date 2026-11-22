import subprocess
import sys
import unittest

from raspberry_pi.control.mock_hardware import (
    HardwareDisconnectedError,
    MockHardware,
    VirtualClock,
)
from raspberry_pi.control.models import (
    ControlDecision,
    ControlInput,
    ControlState,
    DisplayState,
    SensorSnapshot,
)
from raspberry_pi.control.ports import HardwarePort, WakeSignalPort
from raspberry_pi.recognition.provider import IdentityDecision


def replay_sample_sequence():
    clock = VirtualClock(start_monotonic=100.0)
    hardware = MockHardware(clock=clock)
    snapshots = (
        SensorSnapshot(
            cup_present=False,
            level_cm=22.5,
            flow_pulses_total=12,
            sampled_monotonic=100.0,
        ),
        SensorSnapshot(
            cup_present=None,
            level_cm=None,
            flow_pulses_total=7,
            sampled_monotonic=99.5,
            faults=frozenset({"cup_sensor_disconnected", "level_stale"}),
        ),
    )
    rendered = []
    observations = []
    for index, snapshot in enumerate(snapshots):
        clock.advance(0.25)
        hardware.inject_snapshot(snapshot)
        hardware.inject_pir_motion(index == 0)
        hardware.set_read_delay(0.1 * index)
        observations.append(hardware.read_snapshot())
        observations.append(hardware.read_pir_motion())
        hardware.set_pump(index == 1)
        hardware.pulse_watchdog()
        state = DisplayState(
            state=ControlState.IDLE if index == 0 else ControlState.FAULT,
            display_name=None if index == 0 else "Unknown",
            cup_present=snapshot.cup_present,
            level_cm=snapshot.level_cm,
            volume_ml=None,
            fault_code="sensor_fault" if index else None,
        )
        hardware.render(state)
        rendered.append(state)

    return (
        tuple(observations),
        hardware.snapshot_reads,
        hardware.pir_reads,
        hardware.pump_commands,
        hardware.watchdog_pulses,
        hardware.display_updates,
        tuple(rendered),
        clock.monotonic(),
    )


class MockHardwareTests(unittest.TestCase):
    def test_mock_implements_hardware_and_separate_wake_signal_ports(self):
        hardware = MockHardware()

        self.assertIsInstance(hardware, HardwarePort)
        self.assertIsInstance(hardware, WakeSignalPort)

    def test_same_injected_sequence_replays_identical_observations_and_outputs(self):
        self.assertEqual(replay_sample_sequence(), replay_sample_sequence())

    def test_unknown_and_stale_sensor_values_are_returned_without_refreshing_time(self):
        clock = VirtualClock(start_monotonic=8.0)
        hardware = MockHardware(clock=clock)
        clock.advance(10.0)
        stale = SensorSnapshot(
            cup_present=None,
            level_cm=None,
            flow_pulses_total=0,
            sampled_monotonic=8.0,
            faults=frozenset({"sensor_disconnected"}),
        )
        hardware.inject_snapshot(stale)

        self.assertEqual(hardware.read_snapshot(), stale)
        self.assertEqual(hardware.clock.monotonic(), 18.0)
        self.assertEqual(hardware.read_snapshot().sampled_monotonic, 8.0)

    def test_sensor_disconnect_raises_a_specific_error_and_can_be_reconnected(self):
        hardware = MockHardware()
        hardware.disconnect_sensors()

        with self.assertRaises(HardwareDisconnectedError):
            hardware.read_snapshot()

        hardware.reconnect_sensors()
        self.assertIsInstance(hardware.read_snapshot(), SensorSnapshot)

    def test_injected_sensor_read_exception_is_propagated(self):
        hardware = MockHardware()
        hardware.set_read_exception(OSError("sensor read failed"))

        with self.assertRaisesRegex(OSError, "sensor read failed"):
            hardware.read_snapshot()

    def test_read_delay_advances_virtual_time_without_changing_sample_timestamp(self):
        clock = VirtualClock(start_monotonic=5.0)
        hardware = MockHardware(clock=clock)
        snapshot = SensorSnapshot(False, 20.0, 0, 5.0)
        hardware.inject_snapshot(snapshot)
        hardware.set_read_delay(30.0)

        self.assertEqual(hardware.read_snapshot(), snapshot)
        self.assertEqual(clock.monotonic(), 35.0)
        self.assertEqual(snapshot.sampled_monotonic, 5.0)

    def test_pump_commands_and_watchdog_pulses_are_independent_outputs(self):
        clock = VirtualClock(start_monotonic=2.0)
        hardware = MockHardware(clock=clock)

        hardware.pulse_watchdog()
        self.assertFalse(hardware.pump_is_on)
        hardware.set_pump(True)
        self.assertTrue(hardware.pump_is_on)
        hardware.pulse_watchdog()
        hardware.set_pump(False)

        self.assertFalse(hardware.pump_is_on)
        self.assertEqual(hardware.pump_commands, ((2.0, True), (2.0, False)))
        self.assertEqual(hardware.watchdog_pulses, (2.0, 2.0))

    def test_display_render_log_records_the_expected_state_and_virtual_time(self):
        clock = VirtualClock(start_monotonic=2.0)
        hardware = MockHardware(clock=clock)
        state = DisplayState(
            ControlState.DISPENSING,
            "Ada",
            True,
            12.5,
            150.0,
            None,
        )
        clock.advance(0.5)

        hardware.render(state)

        self.assertEqual(hardware.display_updates, ((2.5, state),))

    def test_pir_wake_signal_is_separate_from_the_safety_sensor_snapshot(self):
        hardware = MockHardware()
        hardware.inject_pir_motion(True)

        self.assertTrue(hardware.read_pir_motion())
        self.assertFalse(hasattr(hardware.read_snapshot(), "pir_motion"))

        hardware.inject_pir_motion(None)
        self.assertIsNone(hardware.read_pir_motion())

    def test_faults_and_decreasing_flow_pulse_totals_can_be_replayed(self):
        hardware = MockHardware()
        first = SensorSnapshot(False, 20.0, 10, 0.0)
        second = SensorSnapshot(
            True,
            19.0,
            4,
            0.1,
            faults=frozenset({"flow_counter_regressed"}),
        )
        hardware.inject_snapshot(first)
        first_read = hardware.read_snapshot()
        hardware.inject_snapshot(second)
        second_read = hardware.read_snapshot()

        self.assertEqual(first_read.flow_pulses_total, 10)
        self.assertEqual(second_read.flow_pulses_total, 4)
        self.assertEqual(second_read.faults, frozenset({"flow_counter_regressed"}))

    def test_sensor_snapshot_copies_fault_codes_into_an_immutable_set(self):
        fault_codes = {"sensor_timeout"}
        snapshot = SensorSnapshot(False, 20.0, 0, 1.0, faults=fault_codes)
        fault_codes.add("mutated_after_sample")

        self.assertEqual(snapshot.faults, frozenset({"sensor_timeout"}))
        self.assertIsInstance(snapshot.faults, frozenset)

    def test_control_transfer_models_share_the_planned_contract(self):
        snapshot = SensorSnapshot(False, 20.0, 2, 10.0)
        identity = IdentityDecision(3, "accepted", 9.8, 10.8)
        control_input = ControlInput(
            identity=identity,
            sensors=snapshot,
            now_monotonic=10.0,
            safety_ready=True,
            session_ready=False,
            emergency_stop=False,
            reset_requested=False,
        )
        decision = ControlDecision(
            state=ControlState.ARMING,
            pump_on=False,
            begin_user_id=3,
            stop_reason=None,
            fault_code=None,
            watchdog_healthy=True,
        )
        display = DisplayState(ControlState.ARMING, "Ada", False, 20.0, 0.0, None)

        self.assertIs(control_input.identity, identity)
        self.assertEqual(control_input.sensors, snapshot)
        self.assertEqual(decision.begin_user_id, 3)
        self.assertFalse(decision.pump_on)
        self.assertEqual(display.display_name, "Ada")

    def test_importing_mock_hardware_does_not_load_gpio_libraries(self):
        result = subprocess.run(
            [
                sys.executable,
                "-c",
                "import sys; import raspberry_pi.control.mock_hardware; "
                "assert 'gpiozero' not in sys.modules; "
                "assert 'lgpio' not in sys.modules",
            ],
            check=False,
            capture_output=True,
            text=True,
        )

        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
