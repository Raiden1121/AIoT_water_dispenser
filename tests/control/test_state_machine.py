import unittest
from types import SimpleNamespace

from raspberry_pi.control.config import ControlConfig
from raspberry_pi.control.models import (
    ControlInput,
    ControlState,
    SensorSnapshot,
)
from raspberry_pi.control.state_machine import Controller
from raspberry_pi.recognition.provider import IdentityDecision


def complete_values(**overrides):
    values = {
        "cup_stable_s": 0.5,
        "sensor_max_age_s": 1.0,
        "level_stop_cm": 5.0,
        "level_min_cm": 2.0,
        "level_max_cm": 40.0,
        "max_dispense_s": 20.0,
        "max_pulses": 100,
        "no_flow_timeout_s": 3.0,
        "cooldown_s": 1.0,
        "pulses_per_liter": 450.0,
    }
    values.update(overrides)
    return values


class ControlConfigTests(unittest.TestCase):
    def test_real_mode_with_unmeasured_values_cannot_authorize_dispensing(self):
        config = ControlConfig(mode="real")

        self.assertFalse(config.ready_for_dispense)
        self.assertEqual(
            config.missing_fields,
            (
                "cup_stable_s",
                "sensor_max_age_s",
                "level_stop_cm",
                "level_min_cm",
                "level_max_cm",
                "max_dispense_s",
                "max_pulses",
                "no_flow_timeout_s",
                "cooldown_s",
                "pulses_per_liter",
            ),
        )

    def test_complete_mock_config_uses_explicit_values_and_is_ready(self):
        config = ControlConfig(mode="mock", **complete_values())

        self.assertTrue(config.ready_for_dispense)
        self.assertEqual(config.level_stop_cm, 5.0)
        self.assertEqual(config.max_pulses, 100)

    def test_real_mode_requires_explicit_calibration_confirmation(self):
        values = complete_values()

        self.assertFalse(
            ControlConfig(mode="real", **values).ready_for_dispense
        )
        self.assertTrue(
            ControlConfig(
                mode="real", calibration_confirmed=True, **values
            ).ready_for_dispense
        )

    def test_stop_distance_must_be_inside_valid_sensor_distance_range(self):
        with self.assertRaises(ValueError):
            ControlConfig(
                mode="mock", **complete_values(level_stop_cm=41.0)
            )

    def test_invalid_numeric_safety_limits_are_rejected(self):
        invalid_values = (
            {"cup_stable_s": -0.1},
            {"cup_stable_s": 0.0},
            {"sensor_max_age_s": 0.0},
            {"max_dispense_s": float("inf")},
            {"max_pulses": True},
            {"no_flow_timeout_s": 0.0},
            {"cooldown_s": -1.0},
            {"cooldown_s": 0.0},
            {"pulses_per_liter": 0.0},
            {"cup_stable_s": 10**1000},
        )

        for override in invalid_values:
            with self.subTest(override=override):
                with self.assertRaises(ValueError):
                    ControlConfig(mode="mock", **complete_values(**override))

    def test_unknown_hardware_mode_is_rejected(self):
        with self.assertRaises(ValueError):
            ControlConfig(mode="simulation", **complete_values())
        with self.assertRaises(ValueError):
            ControlConfig(mode=[], **complete_values())


MOCK_CONFIG = ControlConfig(mode="mock", **complete_values())


def identity(user_id, now, *, reason=None, observed=None, expires=None):
    if observed is None:
        observed = now
    if expires is None:
        expires = now + 5.0
    if reason is None:
        reason = "accepted" if user_id is not None else "unknown_identity"
    return IdentityDecision(user_id, reason, observed, expires)


def control_input(
    now,
    *,
    cup=False,
    level=20.0,
    pulses=0,
    sampled=None,
    current_identity=None,
    safety_ready=True,
    session_ready=False,
    emergency_stop=False,
    reset_requested=False,
    faults=frozenset(),
):
    if sampled is None:
        sampled = now
    if current_identity is None:
        current_identity = identity(None, now)
    snapshot = SensorSnapshot(cup, level, pulses, sampled, faults)
    return ControlInput(
        identity=current_identity,
        sensors=snapshot,
        now_monotonic=now,
        safety_ready=safety_ready,
        session_ready=session_ready,
        emergency_stop=emergency_stop,
        reset_requested=reset_requested,
    )


def dispensing_controller(*, user_id=7, start_pulses=10, start_at=0.0):
    controller = Controller(MOCK_CONFIG)
    controller.step(control_input(start_at, cup=False))
    cup_seen_at = start_at + 0.1
    controller.step(
        control_input(
            cup_seen_at,
            cup=True,
            pulses=start_pulses,
            current_identity=identity(user_id, cup_seen_at),
        )
    )
    armed_at = cup_seen_at + MOCK_CONFIG.cup_stable_s
    armed = controller.step(
        control_input(
            armed_at,
            cup=True,
            pulses=start_pulses,
            current_identity=identity(user_id, armed_at),
        )
    )
    if (
        armed.state is not ControlState.ARMING
        or armed.begin_user_id != user_id
        or armed.pump_on
    ):
        raise AssertionError(f"預期 ARMING，實際為 {armed!r}")

    started_at = armed_at + 0.1
    started = controller.step(
        control_input(
            started_at,
            cup=True,
            pulses=start_pulses,
            current_identity=identity(user_id, started_at),
            session_ready=True,
        )
    )
    if started.state is not ControlState.DISPENSING or not started.pump_on:
        raise AssertionError(f"預期開始出水，實際為 {started!r}")
    return controller, started_at


class ControllerStartupTests(unittest.TestCase):
    def test_controller_stays_safe_off_until_safety_is_ready_and_cup_is_removed(self):
        controller = Controller(MOCK_CONFIG)

        not_ready = controller.step(
            control_input(0.0, cup=False, safety_ready=False)
        )
        cup_present = controller.step(control_input(0.1, cup=True))
        cup_removed = controller.step(control_input(0.2, cup=False))

        self.assertEqual(not_ready.state, ControlState.SAFE_OFF)
        self.assertFalse(not_ready.pump_on)
        self.assertEqual(cup_present.state, ControlState.SAFE_OFF)
        self.assertFalse(cup_present.pump_on)
        self.assertEqual(cup_removed.state, ControlState.IDLE)
        self.assertTrue(cup_removed.watchdog_healthy)

    def test_unconfigured_real_device_never_arms(self):
        controller = Controller(ControlConfig(mode="real"))
        decision = controller.step(control_input(0.0, cup=False))

        self.assertEqual(decision.state, ControlState.SAFE_OFF)
        self.assertFalse(decision.pump_on)
        self.assertEqual(decision.fault_code, "configuration_incomplete")

    def test_unknown_multiple_and_expired_identity_cannot_arm(self):
        rejected = (
            identity(None, 1.0, reason="unknown_identity"),
            identity(None, 1.0, reason="multiple_faces"),
            identity(7, 1.0, observed=0.0, expires=0.9),
        )
        for observation in rejected:
            with self.subTest(observation=observation):
                controller = Controller(MOCK_CONFIG)
                controller.step(control_input(0.0, cup=False))
                controller.step(
                    control_input(1.0, cup=True, current_identity=observation)
                )
                result = controller.step(
                    control_input(1.5, cup=True, current_identity=observation)
                )

                self.assertEqual(result.state, ControlState.IDLE)
                self.assertFalse(result.pump_on)
                self.assertIsNone(result.begin_user_id)

    def test_cup_must_remain_present_for_the_full_stability_window(self):
        controller = Controller(MOCK_CONFIG)
        controller.step(control_input(0.0, cup=False))
        controller.step(
            control_input(1.0, cup=True, current_identity=identity(7, 1.0))
        )

        before_window = controller.step(
            control_input(1.49, cup=True, current_identity=identity(7, 1.49))
        )
        at_window = controller.step(
            control_input(1.5, cup=True, current_identity=identity(7, 1.5))
        )

        self.assertEqual(before_window.state, ControlState.IDLE)
        self.assertFalse(before_window.pump_on)
        self.assertEqual(at_window.state, ControlState.ARMING)
        self.assertEqual(at_window.begin_user_id, 7)
        self.assertFalse(at_window.pump_on)

    def test_water_already_at_stop_distance_cannot_start_a_session(self):
        controller = Controller(MOCK_CONFIG)
        controller.step(control_input(0.0, cup=False))
        controller.step(
            control_input(
                1.0,
                cup=True,
                level=MOCK_CONFIG.level_stop_cm,
                current_identity=identity(7, 1.0),
            )
        )
        result = controller.step(
            control_input(
                1.5,
                cup=True,
                level=MOCK_CONFIG.level_stop_cm,
                current_identity=identity(7, 1.5),
            )
        )

        self.assertEqual(result.state, ControlState.IDLE)
        self.assertIsNone(result.begin_user_id)
        self.assertFalse(result.pump_on)

    def test_session_must_be_ready_before_pump_can_start(self):
        controller = Controller(MOCK_CONFIG)
        controller.step(control_input(0.0, cup=False))
        controller.step(
            control_input(1.0, cup=True, current_identity=identity(7, 1.0))
        )
        controller.step(
            control_input(1.5, cup=True, current_identity=identity(7, 1.5))
        )

        waiting = controller.step(
            control_input(1.6, cup=True, current_identity=identity(7, 1.6))
        )

        self.assertEqual(waiting.state, ControlState.ARMING)
        self.assertFalse(waiting.pump_on)
        self.assertIsNone(waiting.begin_user_id)

        started = controller.step(
            control_input(
                1.7,
                cup=True,
                current_identity=identity(7, 1.7),
                session_ready=True,
            )
        )
        self.assertEqual(started.state, ControlState.DISPENSING)
        self.assertTrue(started.pump_on)

    def test_cancelled_arming_session_emits_one_terminal_stop_reason(self):
        cases = (
            (
                "cup_removed",
                control_input(
                    1.6,
                    cup=False,
                    current_identity=identity(7, 1.6),
                    session_ready=True,
                ),
                "cup_removed",
            ),
            (
                "level_reached_before_start",
                control_input(
                    1.6,
                    cup=True,
                    level=MOCK_CONFIG.level_stop_cm,
                    current_identity=identity(7, 1.6),
                    session_ready=True,
                ),
                "sensor_fault",
            ),
            (
                "identity_expired",
                control_input(
                    1.6,
                    cup=True,
                    current_identity=identity(7, 1.6, expires=1.5),
                    session_ready=True,
                ),
                "sensor_fault",
            ),
            (
                "sensor_fault",
                control_input(
                    1.6,
                    cup=True,
                    current_identity=identity(7, 1.6),
                    session_ready=True,
                    faults=frozenset({"level_timeout"}),
                ),
                "sensor_fault",
            ),
        )

        for name, invalid_input, expected_stop_reason in cases:
            with self.subTest(name=name):
                controller = Controller(MOCK_CONFIG)
                controller.step(control_input(0.0, cup=False))
                controller.step(
                    control_input(
                        1.0,
                        cup=True,
                        current_identity=identity(7, 1.0),
                    )
                )
                armed = controller.step(
                    control_input(
                        1.5,
                        cup=True,
                        current_identity=identity(7, 1.5),
                    )
                )
                self.assertEqual(armed.state, ControlState.ARMING)

                stopped = controller.step(invalid_input)

                self.assertEqual(stopped.state, ControlState.FAULT)
                self.assertFalse(stopped.pump_on)
                self.assertEqual(stopped.stop_reason, expected_stop_reason)
                latched = controller.step(
                    control_input(1.7, cup=False, session_ready=True)
                )
                self.assertIsNone(latched.stop_reason)

    def test_flow_counter_restart_before_dispensing_does_not_lock_safe_off(self):
        controller = Controller(MOCK_CONFIG)

        waiting_for_safety = controller.step(
            control_input(0.0, cup=False, pulses=100, safety_ready=False)
        )
        sensor_restarted = controller.step(
            control_input(0.1, cup=False, pulses=0, safety_ready=True)
        )

        self.assertEqual(waiting_for_safety.state, ControlState.SAFE_OFF)
        self.assertFalse(waiting_for_safety.pump_on)
        self.assertEqual(sensor_restarted.state, ControlState.IDLE)
        self.assertFalse(sensor_restarted.pump_on)

    def test_sensor_freshness_boundary_is_inclusive_and_older_sample_faults(self):
        at_boundary = Controller(MOCK_CONFIG)
        at_boundary.step(control_input(0.0, cup=False))
        at_boundary.step(
            control_input(
                1.0,
                cup=True,
                sampled=0.0,
                current_identity=identity(7, 1.0),
            )
        )
        boundary_result = at_boundary.step(
            control_input(
                1.5,
                cup=True,
                sampled=0.5,
                current_identity=identity(7, 1.5),
            )
        )
        self.assertEqual(boundary_result.state, ControlState.ARMING)

        stale = Controller(MOCK_CONFIG)
        stale.step(control_input(0.0, cup=False))
        stale_result = stale.step(
            control_input(1.01, cup=True, sampled=0.0)
        )
        self.assertEqual(stale_result.state, ControlState.FAULT)
        self.assertEqual(stale_result.fault_code, "sensor_fault")
        self.assertFalse(stale_result.pump_on)

    def test_identity_lease_is_valid_at_expiry_boundary_but_not_after(self):
        def at_stable_boundary(expires):
            controller = Controller(MOCK_CONFIG)
            controller.step(control_input(0.0, cup=False))
            controller.step(
                control_input(
                    1.0,
                    cup=True,
                    current_identity=identity(7, 1.0),
                )
            )
            return controller.step(
                control_input(
                    1.5,
                    cup=True,
                    current_identity=identity(
                        7, 1.5, observed=1.0, expires=expires
                    ),
                )
            )

        at_expiry = at_stable_boundary(1.5)
        after_expiry = at_stable_boundary(1.499)

        self.assertEqual(at_expiry.state, ControlState.ARMING)
        self.assertEqual(at_expiry.begin_user_id, 7)
        self.assertEqual(after_expiry.state, ControlState.IDLE)
        self.assertFalse(after_expiry.pump_on)

    def test_malformed_identity_user_id_cannot_authorize_dispensing(self):
        controller = Controller(MOCK_CONFIG)
        controller.step(control_input(0.0, cup=False))
        malformed = SimpleNamespace(
            user_id=True,
            reason="accepted",
            observed_monotonic=1.0,
            expires_monotonic=6.0,
        )
        controller.step(
            control_input(1.0, cup=True, current_identity=malformed)
        )
        result = controller.step(
            control_input(1.5, cup=True, current_identity=malformed)
        )

        self.assertEqual(result.state, ControlState.IDLE)
        self.assertIsNone(result.begin_user_id)
        self.assertFalse(result.pump_on)

    def test_invalid_large_clock_and_sensor_distance_fail_closed(self):
        controller = Controller(MOCK_CONFIG)
        huge_clock = ControlInput(
            identity=identity(None, 0.0),
            sensors=SensorSnapshot(False, 20.0, 0, 0.0),
            now_monotonic=10**1000,
            safety_ready=True,
            session_ready=False,
            emergency_stop=False,
            reset_requested=False,
        )
        clock_result = controller.step(huge_clock)
        self.assertEqual(clock_result.state, ControlState.FAULT)
        self.assertFalse(clock_result.pump_on)

        controller = Controller(MOCK_CONFIG)
        distance_result = controller.step(
            control_input(0.0, cup=False, level=10**1000)
        )
        self.assertEqual(distance_result.state, ControlState.SAFE_OFF)
        self.assertFalse(distance_result.pump_on)


class ControllerDispensingTests(unittest.TestCase):
    def test_identity_change_or_loss_does_not_reassign_or_stop_active_session(self):
        controller, started_at = dispensing_controller()

        changed = controller.step(
            control_input(
                started_at + 0.2,
                cup=True,
                pulses=11,
                current_identity=identity(8, started_at + 0.2),
            )
        )
        missing = controller.step(
            control_input(
                started_at + 0.3,
                cup=True,
                pulses=12,
                current_identity=identity(None, started_at + 0.3),
            )
        )

        self.assertEqual(changed.state, ControlState.DISPENSING)
        self.assertTrue(changed.pump_on)
        self.assertIsNone(changed.begin_user_id)
        self.assertEqual(controller.active_user_id, 7)
        self.assertEqual(missing.state, ControlState.DISPENSING)
        self.assertTrue(missing.pump_on)
        self.assertIsNone(missing.begin_user_id)
        self.assertEqual(controller.active_user_id, 7)

    def test_lost_safety_readiness_stops_and_latches_active_session(self):
        controller, started_at = dispensing_controller()
        result = controller.step(
            control_input(
                started_at + 0.2,
                cup=True,
                pulses=10,
                safety_ready=False,
            )
        )

        self.assertEqual(result.state, ControlState.FAULT)
        self.assertFalse(result.pump_on)
        self.assertEqual(result.stop_reason, "sensor_fault")

    def test_level_stop_line_is_a_normal_stop_at_exact_boundary(self):
        controller, started_at = dispensing_controller()
        result = controller.step(
            control_input(
                started_at + 0.2,
                cup=True,
                level=MOCK_CONFIG.level_stop_cm,
                pulses=12,
            )
        )

        self.assertEqual(result.state, ControlState.COOLDOWN)
        self.assertFalse(result.pump_on)
        self.assertEqual(result.stop_reason, "level_reached")
        self.assertIsNone(result.fault_code)

    def test_cup_removal_stops_pump_and_enters_cooldown(self):
        controller, started_at = dispensing_controller()
        result = controller.step(
            control_input(started_at + 0.2, cup=False, pulses=12)
        )

        self.assertEqual(result.state, ControlState.COOLDOWN)
        self.assertFalse(result.pump_on)
        self.assertEqual(result.stop_reason, "cup_removed")

    def test_same_cup_cannot_restart_until_removed_and_cooldown_finishes(self):
        controller, started_at = dispensing_controller()
        controller.step(
            control_input(
                started_at + 0.2,
                cup=True,
                level=MOCK_CONFIG.level_stop_cm,
                pulses=12,
            )
        )

        same_cup_after_cooldown = controller.step(
            control_input(started_at + 1.0, cup=True, pulses=12)
        )
        still_cooling = controller.step(
            control_input(started_at + 1.1, cup=False, pulses=12)
        )
        ready_after_removal = controller.step(
            control_input(started_at + 1.2, cup=False, pulses=12)
        )

        self.assertEqual(same_cup_after_cooldown.state, ControlState.COOLDOWN)
        self.assertFalse(same_cup_after_cooldown.pump_on)
        self.assertEqual(still_cooling.state, ControlState.COOLDOWN)
        self.assertEqual(ready_after_removal.state, ControlState.IDLE)
        self.assertFalse(ready_after_removal.pump_on)

    def test_sensor_failure_stops_and_latches_fault(self):
        scenarios = (
            {"cup": None},
            {"level": None},
            {"faults": frozenset({"level_timeout"})},
        )
        for changes in scenarios:
            with self.subTest(changes=changes):
                controller, started_at = dispensing_controller()
                sample_changes = {"cup": True, "pulses": 11}
                sample_changes.update(changes)
                result = controller.step(
                    control_input(
                        started_at + 0.2,
                        **sample_changes,
                    )
                )

                self.assertEqual(result.state, ControlState.FAULT)
                self.assertFalse(result.pump_on)
                self.assertEqual(result.stop_reason, "sensor_fault")
                self.assertEqual(result.fault_code, "sensor_fault")

    def test_flow_sensor_fault_stops_before_a_simultaneous_normal_level_stop(self):
        controller, started_at = dispensing_controller()
        result = controller.step(
            control_input(
                started_at + 0.2,
                cup=True,
                level=MOCK_CONFIG.level_stop_cm,
                pulses=9,
            )
        )

        self.assertEqual(result.state, ControlState.FAULT)
        self.assertFalse(result.pump_on)
        self.assertEqual(result.stop_reason, "flow_sensor_fault")
        self.assertEqual(result.fault_code, "flow_sensor_fault")

    def test_manual_fault_reset_rebaselines_a_restarted_flow_counter(self):
        controller, started_at = dispensing_controller(start_pulses=10)
        flow_regression = controller.step(
            control_input(
                started_at + 0.2,
                cup=True,
                pulses=9,
            )
        )
        reset = controller.step(
            control_input(
                started_at + 0.3,
                cup=False,
                pulses=0,
                reset_requested=True,
            )
        )
        self_check = controller.step(
            control_input(started_at + 0.4, cup=False, pulses=0)
        )

        self.assertEqual(flow_regression.state, ControlState.FAULT)
        self.assertFalse(flow_regression.pump_on)
        self.assertEqual(flow_regression.stop_reason, "flow_sensor_fault")
        self.assertEqual(reset.state, ControlState.SAFE_OFF)
        self.assertFalse(reset.pump_on)
        self.assertEqual(self_check.state, ControlState.IDLE)
        self.assertFalse(self_check.pump_on)

    def test_sensor_sample_timestamp_cannot_regress(self):
        controller, started_at = dispensing_controller()
        result = controller.step(
            control_input(
                started_at + 0.2,
                cup=True,
                pulses=11,
                sampled=started_at - 0.01,
            )
        )

        self.assertEqual(result.state, ControlState.FAULT)
        self.assertFalse(result.pump_on)
        self.assertEqual(result.fault_code, "sensor_fault")

    def test_no_flow_timeout_stops_at_exact_deadline(self):
        controller, started_at = dispensing_controller()
        result = controller.step(
            control_input(
                started_at + MOCK_CONFIG.no_flow_timeout_s,
                cup=True,
                pulses=10,
            )
        )

        self.assertEqual(result.state, ControlState.FAULT)
        self.assertFalse(result.pump_on)
        self.assertEqual(result.stop_reason, "no_flow")
        self.assertEqual(result.fault_code, "no_flow")

    def test_new_flow_pulse_resets_no_flow_deadline(self):
        controller, started_at = dispensing_controller()
        progress = controller.step(
            control_input(
                started_at + 2.9,
                cup=True,
                pulses=11,
            )
        )
        result = controller.step(
            control_input(
                started_at + 5.0,
                cup=True,
                pulses=11,
            )
        )

        self.assertEqual(progress.state, ControlState.DISPENSING)
        self.assertTrue(progress.pump_on)
        self.assertEqual(result.state, ControlState.DISPENSING)
        self.assertTrue(result.pump_on)

    def test_maximum_dispense_timeout_stops_pump_and_latches_fault(self):
        controller, started_at = dispensing_controller()
        result = controller.step(
            control_input(
                started_at + MOCK_CONFIG.max_dispense_s,
                cup=True,
                pulses=11,
            )
        )

        self.assertEqual(result.state, ControlState.FAULT)
        self.assertFalse(result.pump_on)
        self.assertEqual(result.stop_reason, "timeout")

    def test_flow_limit_stops_at_and_above_session_pulse_delta(self):
        for pulse_delta in (MOCK_CONFIG.max_pulses, MOCK_CONFIG.max_pulses + 1):
            with self.subTest(pulse_delta=pulse_delta):
                controller, started_at = dispensing_controller(start_pulses=10)
                result = controller.step(
                    control_input(
                        started_at + 0.2,
                        cup=True,
                        pulses=10 + pulse_delta,
                    )
                )

                self.assertEqual(result.state, ControlState.FAULT)
                self.assertFalse(result.pump_on)
                self.assertEqual(result.stop_reason, "flow_limit")

    def test_emergency_stop_latches_fault_until_manual_reset_and_recheck(self):
        controller, started_at = dispensing_controller()
        stopped = controller.step(
            control_input(
                started_at + 0.2,
                cup=True,
                pulses=11,
                emergency_stop=True,
            )
        )
        blocked_reset = controller.step(
            control_input(
                started_at + 0.3,
                cup=False,
                pulses=10,
                emergency_stop=True,
                reset_requested=True,
            )
        )
        reset = controller.step(
            control_input(
                started_at + 0.4,
                cup=False,
                pulses=10,
                reset_requested=True,
            )
        )
        self.assertEqual(stopped.state, ControlState.FAULT)
        self.assertFalse(stopped.pump_on)
        self.assertEqual(stopped.stop_reason, "emergency_stop")
        self.assertEqual(blocked_reset.state, ControlState.FAULT)
        self.assertFalse(blocked_reset.pump_on)
        self.assertEqual(reset.state, ControlState.SAFE_OFF)
        self.assertFalse(reset.pump_on)

        ready = controller.step(
            control_input(started_at + 0.5, cup=False, pulses=10)
        )
        self.assertEqual(ready.state, ControlState.IDLE)
        self.assertFalse(ready.pump_on)

    def test_fault_reset_requires_cup_removed_and_safety_ready(self):
        controller, started_at = dispensing_controller()
        controller.step(
            control_input(
                started_at + 0.2,
                cup=True,
                pulses=10,
                faults=frozenset({"level_timeout"}),
            )
        )

        cup_present = controller.step(
            control_input(
                started_at + 0.3,
                cup=True,
                pulses=10,
                reset_requested=True,
            )
        )
        interlock_not_ready = controller.step(
            control_input(
                started_at + 0.4,
                cup=False,
                pulses=10,
                safety_ready=False,
                reset_requested=True,
            )
        )

        self.assertEqual(cup_present.state, ControlState.FAULT)
        self.assertFalse(cup_present.pump_on)
        self.assertEqual(interlock_not_ready.state, ControlState.FAULT)
        self.assertFalse(interlock_not_ready.pump_on)

    def test_invalid_water_range_and_emergency_stop_preempt_normal_stops(self):
        controller, started_at = dispensing_controller()
        out_of_range = controller.step(
            control_input(
                started_at + 0.2,
                cup=True,
                level=MOCK_CONFIG.level_max_cm + 1.0,
                pulses=11,
            )
        )
        self.assertEqual(out_of_range.state, ControlState.FAULT)
        self.assertEqual(out_of_range.fault_code, "sensor_fault")
        self.assertFalse(out_of_range.pump_on)

        controller, started_at = dispensing_controller()
        emergency_at_level = controller.step(
            control_input(
                started_at + 0.2,
                cup=True,
                level=MOCK_CONFIG.level_stop_cm,
                pulses=11,
                emergency_stop=True,
            )
        )
        self.assertEqual(emergency_at_level.state, ControlState.FAULT)
        self.assertEqual(emergency_at_level.stop_reason, "emergency_stop")
        self.assertFalse(emergency_at_level.pump_on)

    def test_controller_import_does_not_load_database_or_gpio_libraries(self):
        import subprocess
        import sys

        result = subprocess.run(
            [
                sys.executable,
                "-c",
                "import sys; import raspberry_pi.control.state_machine; "
                "assert 'sqlite3' not in sys.modules; "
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
