import sqlite3
import tempfile
import threading
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from raspberry_pi.api.db import open_app_db
from raspberry_pi.api.models import SessionStatus, StopReason
from raspberry_pi.api.repository import SessionRepository
from raspberry_pi.control.config import ControlConfig
from raspberry_pi.control.mock_hardware import MockHardware, VirtualClock
from raspberry_pi.control.models import ControlState, SensorSnapshot
from raspberry_pi.control.state_machine import Controller
from raspberry_pi.control.service import ControlService
from raspberry_pi.recognition.provider import IdentityDecision


SESSION_ID = "7b85d456-55e1-4eef-9eac-5b1ac2fc8c20"
UTC_ORIGIN = datetime(2026, 11, 22, 0, 0, tzinfo=timezone.utc)
MOCK_CONFIG = ControlConfig(
    mode="mock",
    cup_stable_s=0.5,
    sensor_max_age_s=1.0,
    level_stop_cm=5.0,
    level_min_cm=2.0,
    level_max_cm=40.0,
    max_dispense_s=20.0,
    max_pulses=100,
    no_flow_timeout_s=3.0,
    cooldown_s=1.0,
    pulses_per_liter=450.0,
)


class RecordingHardware(MockHardware):
    def __init__(self, *, clock, events):
        super().__init__(
            clock=clock,
            initial_snapshot=SensorSnapshot(False, 20.0, 10, clock.monotonic()),
        )
        self.events = events
        self.fail_off_count = 0
        self.block_reads = False
        self.read_count = 0
        self.read_entered = threading.Event()
        self.release_read = threading.Event()

    def read_snapshot(self):
        self.read_count += 1
        if self.block_reads:
            if self.read_entered.is_set():
                raise RuntimeError("control tick attempted a blocking sensor read")
            self.read_entered.set()
            if not self.release_read.wait(timeout=3):
                raise TimeoutError("blocking sensor test was not released")
        return super().read_snapshot()

    def set_pump(self, enabled):
        self.events.append(("pump", self.clock.monotonic(), enabled))
        if not enabled and self.fail_off_count:
            self.fail_off_count -= 1
            raise ConnectionError("injected pump-off command error")
        super().set_pump(enabled)

    def pulse_watchdog(self):
        self.events.append(("watchdog", self.clock.monotonic()))
        super().pulse_watchdog()

    def render(self, state):
        raise AssertionError("LCD render must be handled outside the safety tick")


class RecordingRepository:
    def __init__(self, inner, events):
        self.inner = inner
        self.events = events
        self.fail_begin = False
        self.fail_after_begin_commit = False
        self.fail_after_finish_commit = False

    def begin_session(self, session_id, user_id, started_at_utc):
        self.events.append(("begin", session_id, user_id))
        if self.fail_begin:
            raise sqlite3.OperationalError("database is locked")
        created = self.inner.begin_session(session_id, user_id, started_at_utc)
        if self.fail_after_begin_commit:
            self.fail_after_begin_commit = False
            raise sqlite3.OperationalError("connection lost after begin commit")
        return created

    def get_session(self, session_id):
        return self.inner.get_session(session_id)

    def finish_session(
        self, session_id, ended_at_utc, pulses, volume_ml, stop_reason
    ):
        self.events.append(
            ("finish", session_id, ended_at_utc, pulses, volume_ml, stop_reason)
        )
        record = self.inner.finish_session(
            session_id, ended_at_utc, pulses, volume_ml, stop_reason
        )
        if self.fail_after_finish_commit:
            self.fail_after_finish_commit = False
            raise sqlite3.OperationalError("connection lost after commit")
        return record


class RaisingController:
    def __init__(self, inner, *, raise_on_call):
        self.inner = inner
        self.raise_on_call = raise_on_call
        self.calls = 0

    @property
    def config(self):
        return self.inner.config

    @property
    def state(self):
        return self.inner.state

    @property
    def active_user_id(self):
        return self.inner.active_user_id

    def step(self, control_input):
        self.calls += 1
        if self.calls == self.raise_on_call:
            raise RuntimeError("injected controller error")
        return self.inner.step(control_input)


class InvalidAfterController(RaisingController):
    def step(self, control_input):
        self.calls += 1
        if self.calls == self.raise_on_call:
            return None
        return self.inner.step(control_input)


class FailOnceMonotonic:
    def __init__(self, clock, *, fail_on_call):
        self.clock = clock
        self.fail_on_call = fail_on_call
        self.calls = 0

    def __call__(self):
        self.calls += 1
        if self.calls == self.fail_on_call:
            raise RuntimeError("injected post-commit monotonic failure")
        return self.clock.monotonic()


class MockDispenseServiceTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.database_path = Path(self.temporary_directory.name) / "app.sqlite3"
        self.connection = open_app_db(self.database_path)
        self.connection.executemany(
            "INSERT INTO users(username, display_name, password_hash, active) "
            "VALUES (?, ?, 'test-hash', 1)",
            (("ada", "Ada",), ("grace", "Grace",)),
        )
        self.connection.commit()

    def tearDown(self):
        self.connection.close()
        self.temporary_directory.cleanup()

    def make_rig(
        self,
        *,
        controller=None,
        session_id=SESSION_ID,
        hardware_type=RecordingHardware,
        monotonic=None,
        clock=None,
    ):
        events = []
        clock = clock or VirtualClock()
        hardware = hardware_type(clock=clock, events=events)
        repository = RecordingRepository(
            SessionRepository(self.connection, busy_timeout_ms=25), events
        )
        if controller is None:
            controller = Controller(MOCK_CONFIG)
        service = ControlService(
            controller=controller,
            hardware=hardware,
            sessions=repository,
            monotonic=monotonic or clock.monotonic,
            utc_now=lambda: UTC_ORIGIN + timedelta(seconds=clock.monotonic()),
            session_id_factory=lambda: session_id,
        )
        return service, hardware, repository, clock, events

    @staticmethod
    def run_tick(service, **kwargs):
        """Run one sensor acquisition sample before one control tick."""
        service.sample_hardware()
        return service.tick(**kwargs)

    @staticmethod
    def inject(hardware, clock, *, cup, level=20.0, pulses=10, sampled=None, faults=()):
        if sampled is None:
            sampled = clock.monotonic()
        hardware.inject_snapshot(
            SensorSnapshot(cup, level, pulses, sampled, frozenset(faults))
        )

    def prepare_arming(self, service, hardware, clock, *, user_id=1):
        self.run_tick(service)
        service.publish_identity(
            IdentityDecision(
                user_id=user_id,
                reason="accepted",
                observed_monotonic=0.0,
                expires_monotonic=10.0,
            )
        )
        clock.advance(0.1)
        self.inject(hardware, clock, cup=True)
        self.run_tick(service)
        clock.advance(0.5)
        self.inject(hardware, clock, cup=True)
        return self.run_tick(service)

    def prepare_dispensing(self, service, hardware, clock, *, user_id=1):
        arming = self.prepare_arming(service, hardware, clock, user_id=user_id)
        self.assertEqual(arming.decision.state, ControlState.ARMING)
        self.assertFalse(arming.decision.pump_on)
        self.assertEqual(arming.decision.begin_user_id, user_id)
        clock.advance(0.1)
        self.inject(hardware, clock, cup=True, pulses=10)
        started = self.run_tick(service)
        self.assertEqual(started.decision.state, ControlState.DISPENSING)
        self.assertTrue(started.decision.pump_on)
        return started

    def test_complete_flow_creates_one_session_and_turns_pump_off_before_finish(self):
        service, hardware, repository, clock, events = self.make_rig()
        self.prepare_dispensing(service, hardware, clock)

        clock.advance(0.3)
        self.inject(hardware, clock, cup=True, level=MOCK_CONFIG.level_stop_cm, pulses=50)
        stopped = self.run_tick(service)

        self.assertEqual(stopped.decision.state, ControlState.COOLDOWN)
        self.assertFalse(stopped.decision.pump_on)
        self.assertEqual(stopped.decision.stop_reason, "level_reached")
        self.assertEqual(stopped.persisted_record.status, SessionStatus.COMPLETED)
        self.assertEqual(stopped.persisted_record.stop_reason, StopReason.LEVEL_REACHED)
        self.assertEqual(stopped.persisted_record.pulses, 40)
        self.assertAlmostEqual(stopped.persisted_record.volume_ml, 40 / 450 * 1000)
        self.assertEqual(
            self.connection.execute(
                "SELECT COUNT(*) FROM dispense_sessions WHERE session_id=?",
                (SESSION_ID,),
            ).fetchone()[0],
            1,
        )

        off_index = events.index(("pump", clock.monotonic(), False))
        finish_index = next(i for i, event in enumerate(events) if event[0] == "finish")
        self.assertLess(off_index, finish_index)
        self.assertFalse(hardware.pump_is_on)
        self.assertLess(hardware.watchdog_pulses[-1], clock.monotonic())
        display = service.get_display_update()
        self.assertEqual(display.state, ControlState.COOLDOWN)
        self.assertAlmostEqual(display.volume_ml, 40 / 450 * 1000)

    def test_arming_requires_a_new_sensor_sample_after_session_commit(self):
        service, hardware, _, clock, _ = self.make_rig()
        arming = self.prepare_arming(service, hardware, clock)
        committed_sample = hardware.snapshot_reads[-1]

        without_new_sample = service.tick()
        self.assertEqual(without_new_sample.decision.state, ControlState.ARMING)
        self.assertFalse(without_new_sample.decision.pump_on)
        self.assertFalse(hardware.pump_is_on)

        service.publish_sensor_snapshot(committed_sample)
        republished_old_sample = service.tick()
        self.assertEqual(republished_old_sample.decision.state, ControlState.ARMING)
        self.assertFalse(republished_old_sample.decision.pump_on)
        self.assertFalse(hardware.pump_is_on)

        clock.advance(0.1)
        self.inject(hardware, clock, cup=True)
        started = self.run_tick(service)
        self.assertEqual(started.decision.state, ControlState.DISPENSING)
        self.assertTrue(started.decision.pump_on)
        self.assertEqual(arming.session_id, started.session_id)

    def test_fresh_post_commit_sample_with_removed_cup_cancels_without_pumping(self):
        service, hardware, _, clock, _ = self.make_rig()
        arming = self.prepare_arming(service, hardware, clock)

        clock.advance(0.1)
        self.inject(hardware, clock, cup=False)
        cancelled = self.run_tick(service)

        self.assertEqual(cancelled.decision.state, ControlState.FAULT)
        self.assertEqual(cancelled.persisted_record.stop_reason, StopReason.CUP_REMOVED)
        self.assertEqual(cancelled.persisted_record.pulses, 0)
        self.assertEqual(cancelled.persisted_record.volume_ml, 0.0)
        self.assertEqual(cancelled.session_id, arming.session_id)
        self.assertFalse(hardware.pump_is_on)
        self.assertFalse(any(command[1] for command in hardware.pump_commands))

    def test_replaying_identical_input_produces_identical_session_and_commands(self):
        def replay_once():
            service, hardware, _, clock, events = self.make_rig()
            self.prepare_dispensing(service, hardware, clock)
            clock.advance(0.3)
            self.inject(
                hardware,
                clock,
                cup=True,
                level=MOCK_CONFIG.level_stop_cm,
                pulses=50,
            )
            result = self.run_tick(service)
            row = self.connection.execute(
                "SELECT session_id, user_id, status, pulses, volume_ml, stop_reason "
                "FROM dispense_sessions"
            ).fetchone()
            return result, tuple(row), tuple(events), hardware.pump_commands

        first = replay_once()
        self.connection.execute("DELETE FROM fault_events")
        self.connection.execute("DELETE FROM dispense_sessions")
        self.connection.commit()
        second = replay_once()

        self.assertEqual(first[0].decision.stop_reason, "level_reached")
        self.assertEqual(first[1:], second[1:])

    def test_unknown_or_multiple_identity_never_creates_a_session(self):
        service, hardware, _, clock, _ = self.make_rig()
        self.run_tick(service)
        service.publish_identity(
            IdentityDecision(1, "accepted", 0.0, 10.0)
        )
        service.publish_identity(
            IdentityDecision(None, "multiple_faces", 0.0, 10.0)
        )
        clock.advance(0.1)
        self.inject(hardware, clock, cup=True)
        self.run_tick(service)
        clock.advance(0.5)
        self.inject(hardware, clock, cup=True)
        result = self.run_tick(service)

        self.assertEqual(result.decision.state, ControlState.IDLE)
        self.assertFalse(result.decision.pump_on)
        self.assertEqual(
            self.connection.execute("SELECT COUNT(*) FROM dispense_sessions").fetchone()[0],
            0,
        )
        self.assertFalse(any(command[1] for command in hardware.pump_commands))
        self.assertEqual(service.display_queue.maxsize, 1)
        self.assertEqual(service.display_queue.qsize(), 1)

    def test_existing_session_retry_is_not_new_pump_authorization(self):
        service, hardware, repository, clock, _ = self.make_rig()
        repository.inner.begin_session(
            SESSION_ID,
            1,
            "2026-11-22T00:00:00.600000Z",
        )
        result = self.prepare_arming(service, hardware, clock)

        self.assertEqual(result.decision.state, ControlState.FAULT)
        self.assertEqual(result.service_fault, "session_replay")
        self.assertFalse(result.decision.pump_on)
        self.assertFalse(any(command[1] for command in hardware.pump_commands))

    def test_session_cancelled_during_arming_is_finished_without_pumping(self):
        service, hardware, _, clock, events = self.make_rig()
        self.prepare_arming(service, hardware, clock)

        clock.advance(0.1)
        self.inject(hardware, clock, cup=False)
        cancelled = self.run_tick(service)

        self.assertEqual(cancelled.decision.state, ControlState.FAULT)
        self.assertEqual(cancelled.persisted_record.stop_reason, StopReason.CUP_REMOVED)
        self.assertEqual(cancelled.persisted_record.pulses, 0)
        self.assertEqual(cancelled.persisted_record.volume_ml, 0.0)
        self.assertFalse(any(command[1] for command in hardware.pump_commands))
        self.assertEqual(events[-1][0], "finish")

    def test_database_begin_failure_latches_fault_without_pumping(self):
        service, hardware, repository, clock, _ = self.make_rig()
        repository.fail_begin = True
        self.run_tick(service)
        service.publish_identity(
            IdentityDecision(1, "accepted", 0.0, 10.0)
        )
        clock.advance(0.1)
        self.inject(hardware, clock, cup=True)
        self.run_tick(service)
        clock.advance(0.5)
        self.inject(hardware, clock, cup=True)
        result = self.run_tick(service)

        self.assertEqual(result.decision.state, ControlState.FAULT)
        self.assertEqual(result.service_fault, "database_begin_error")
        self.assertFalse(result.decision.pump_on)
        self.assertFalse(any(command[1] for command in hardware.pump_commands))
        self.assertEqual(
            self.connection.execute("SELECT COUNT(*) FROM dispense_sessions").fetchone()[0],
            0,
        )
        self.assertLess(hardware.watchdog_pulses[-1], clock.monotonic())

    def test_inactive_user_begin_rejection_has_no_pending_session_and_can_reset(self):
        service, hardware, _, clock, _ = self.make_rig()
        self.run_tick(service)
        service.publish_identity(IdentityDecision(1, "accepted", 0.0, 10.0))
        clock.advance(0.1)
        self.inject(hardware, clock, cup=True)
        self.run_tick(service)
        self.connection.execute("UPDATE users SET active=0 WHERE id=1")
        self.connection.commit()
        clock.advance(0.5)
        self.inject(hardware, clock, cup=True)

        rejected = self.run_tick(service)

        self.assertEqual(rejected.service_fault, "user_not_eligible")
        self.assertFalse(rejected.pending_finalize)
        self.assertEqual(
            self.connection.execute("SELECT COUNT(*) FROM dispense_sessions").fetchone()[0],
            0,
        )
        self.assertFalse(any(command[1] for command in hardware.pump_commands))
        self.assertTrue(service.reset_fault())

    def test_ambiguous_uncommitted_begin_disabled_user_rejection_can_reset(self):
        service, hardware, repository, clock, _ = self.make_rig()
        repository.fail_begin = True
        self.run_tick(service)
        service.publish_identity(IdentityDecision(1, "accepted", 0.0, 10.0))
        clock.advance(0.1)
        self.inject(hardware, clock, cup=True)
        self.run_tick(service)
        clock.advance(0.5)
        self.inject(hardware, clock, cup=True)

        ambiguous = self.run_tick(service)

        self.assertEqual(ambiguous.service_fault, "database_begin_error")
        self.assertTrue(ambiguous.pending_finalize)
        self.assertEqual(
            self.connection.execute("SELECT COUNT(*) FROM dispense_sessions").fetchone()[0],
            0,
        )
        self.connection.execute("UPDATE users SET active=0 WHERE id=1")
        self.connection.commit()
        repository.fail_begin = False

        rejected = service.tick()

        self.assertEqual(rejected.service_fault, "database_begin_error")
        self.assertFalse(rejected.pending_finalize)
        self.assertEqual(
            self.connection.execute("SELECT COUNT(*) FROM dispense_sessions").fetchone()[0],
            0,
        )
        self.assertFalse(any(command[1] for command in hardware.pump_commands))
        self.assertTrue(service.reset_fault())

    def test_begin_commit_with_lost_response_is_reconciled_without_pumping(self):
        service, hardware, repository, clock, _ = self.make_rig()
        self.run_tick(service)
        service.publish_identity(IdentityDecision(1, "accepted", 0.0, 10.0))
        clock.advance(0.1)
        self.inject(hardware, clock, cup=True)
        self.run_tick(service)
        clock.advance(0.5)
        self.inject(hardware, clock, cup=True)
        repository.fail_after_begin_commit = True

        ambiguous = self.run_tick(service)

        self.assertEqual(ambiguous.service_fault, "database_begin_error")
        self.assertTrue(ambiguous.pending_finalize)
        self.assertEqual(
            self.connection.execute(
                "SELECT status FROM dispense_sessions WHERE session_id=?",
                (SESSION_ID,),
            ).fetchone()[0],
            "running",
        )
        self.assertFalse(service.reset_fault())
        self.assertFalse(any(command[1] for command in hardware.pump_commands))
        self.connection.execute("UPDATE users SET active=0 WHERE id=1")
        self.connection.commit()

        reconciled = service.tick()

        self.assertFalse(reconciled.pending_finalize)
        self.assertEqual(reconciled.service_fault, "database_begin_error")
        self.assertEqual(
            tuple(
                self.connection.execute(
                    "SELECT status, pulses, volume_ml, stop_reason "
                    "FROM dispense_sessions WHERE session_id=?",
                    (SESSION_ID,),
                ).fetchone()
            ),
            ("interrupted", 0, 0.0, "sensor_fault"),
        )
        self.assertEqual(
            self.connection.execute(
                "SELECT COUNT(*) FROM dispense_sessions WHERE session_id=?",
                (SESSION_ID,),
            ).fetchone()[0],
            1,
        )
        self.assertTrue(service.reset_fault())

    def test_post_commit_clock_failure_keeps_pump_off_and_finalizes_known_row(self):
        clock = VirtualClock()
        monotonic = FailOnceMonotonic(clock, fail_on_call=4)
        service, hardware, _, clock, _ = self.make_rig(
            monotonic=monotonic, clock=clock
        )

        result = self.prepare_arming(service, hardware, clock)

        self.assertEqual(result.service_fault, "clock_error")
        self.assertFalse(result.decision.pump_on)
        self.assertTrue(result.pending_finalize)
        self.assertEqual(
            self.connection.execute(
                "SELECT status FROM dispense_sessions WHERE session_id=?",
                (SESSION_ID,),
            ).fetchone()[0],
            "running",
        )
        self.assertFalse(any(command[1] for command in hardware.pump_commands))

        finalized = service.tick()

        self.assertEqual(finalized.service_fault, "clock_error")
        self.assertEqual(finalized.persisted_record.status, SessionStatus.INTERRUPTED)
        self.assertEqual(finalized.persisted_record.stop_reason, StopReason.SENSOR_FAULT)
        self.assertFalse(finalized.pending_finalize)
        self.assertFalse(any(command[1] for command in hardware.pump_commands))

    def test_ambiguous_begin_does_not_claim_an_existing_terminal_session(self):
        service, hardware, repository, clock, _ = self.make_rig()
        repository.fail_begin = True
        self.run_tick(service)
        service.publish_identity(IdentityDecision(1, "accepted", 0.0, 10.0))
        clock.advance(0.1)
        self.inject(hardware, clock, cup=True)
        self.run_tick(service)
        clock.advance(0.5)
        self.inject(hardware, clock, cup=True)
        failed_begin = self.run_tick(service)
        self.assertTrue(failed_begin.pending_finalize)

        repository.fail_begin = False
        started_at = "2026-11-22T00:00:00.600000Z"
        repository.inner.begin_session(SESSION_ID, 1, started_at)
        repository.inner.finish_session(
            SESSION_ID,
            "2026-11-22T00:00:00.700000Z",
            0,
            0.0,
            StopReason.LEVEL_REACHED,
        )
        reconciled = service.tick()

        self.assertFalse(reconciled.pending_finalize)
        self.assertIsNone(reconciled.persisted_record)
        self.assertIsNone(reconciled.session_id)
        self.assertEqual(
            tuple(
                self.connection.execute(
                    "SELECT status, stop_reason FROM dispense_sessions "
                    "WHERE session_id=?",
                    (SESSION_ID,),
                ).fetchone()
            ),
            ("completed", "level_reached"),
        )
        self.assertFalse(any(command[1] for command in hardware.pump_commands))
        self.assertTrue(service.reset_fault())

    def test_cup_removal_stops_then_records_interrupted_session(self):
        service, hardware, _, clock, events = self.make_rig()
        self.prepare_dispensing(service, hardware, clock)

        clock.advance(0.2)
        self.inject(hardware, clock, cup=False, pulses=30)
        event_start = len(events)
        stopped = self.run_tick(service)

        self.assertEqual(stopped.decision.state, ControlState.COOLDOWN)
        self.assertEqual(stopped.decision.stop_reason, "cup_removed")
        self.assertEqual(stopped.persisted_record.status, SessionStatus.INTERRUPTED)
        self.assertEqual(stopped.persisted_record.stop_reason, StopReason.CUP_REMOVED)
        self.assertFalse(hardware.pump_is_on)
        stop_events = events[event_start:]
        off_index = max(
            i for i, event in enumerate(stop_events)
            if event[0] == "pump" and event[2] is False
        )
        finish_index = next(i for i, event in enumerate(stop_events) if event[0] == "finish")
        self.assertLess(off_index, finish_index)
        self.assertNotEqual(hardware.watchdog_pulses[-1], clock.monotonic())

    def test_stale_sensor_stops_pump_and_records_unknown_volume(self):
        service, hardware, _, clock, _ = self.make_rig()
        self.prepare_dispensing(service, hardware, clock)

        clock.advance(0.2)
        self.inject(hardware, clock, cup=True, pulses=30, sampled=0.0)
        stopped = self.run_tick(service)

        self.assertEqual(stopped.decision.state, ControlState.FAULT)
        self.assertEqual(stopped.persisted_record.stop_reason, StopReason.SENSOR_FAULT)
        self.assertIsNone(stopped.persisted_record.volume_ml)
        self.assertFalse(stopped.decision.pump_on)
        self.assertFalse(hardware.pump_is_on)
        self.assertNotEqual(hardware.watchdog_pulses[-1], clock.monotonic())

    def test_controller_exception_attempts_stop_and_latches_service_fault(self):
        inner = Controller(MOCK_CONFIG)
        raising = RaisingController(inner, raise_on_call=5)
        service, hardware, _, clock, events = self.make_rig(controller=raising)
        self.prepare_dispensing(service, hardware, clock)

        clock.advance(0.1)
        self.inject(hardware, clock, cup=True, pulses=20)
        result = self.run_tick(service)

        self.assertEqual(result.decision.state, ControlState.FAULT)
        self.assertEqual(result.service_fault, "controller_error")
        self.assertFalse(result.decision.pump_on)
        self.assertFalse(hardware.pump_is_on)
        self.assertEqual(
            tuple(
                self.connection.execute(
                    "SELECT status, stop_reason, volume_ml FROM dispense_sessions"
                ).fetchone()
            ),
            ("interrupted", "sensor_fault", None),
        )
        self.assertEqual(events[-1][0], "finish")
        self.assertNotEqual(hardware.watchdog_pulses[-1], clock.monotonic())

    def test_failed_pump_off_retries_before_finalizing_owned_session(self):
        inner = Controller(MOCK_CONFIG)
        raising = RaisingController(inner, raise_on_call=5)
        service, hardware, _, clock, _ = self.make_rig(controller=raising)
        self.prepare_dispensing(service, hardware, clock)
        hardware.fail_off_count = 1

        clock.advance(0.1)
        self.inject(hardware, clock, cup=True, pulses=20)
        failed_stop = self.run_tick(service)
        self.assertEqual(failed_stop.service_fault, "controller_error")
        self.assertTrue(failed_stop.pending_finalize)
        self.assertTrue(hardware.pump_is_on)

        retry = self.run_tick(service)

        self.assertEqual(retry.decision.state, ControlState.FAULT)
        self.assertFalse(retry.pending_finalize)
        self.assertFalse(hardware.pump_is_on)
        self.assertEqual(
            tuple(
                self.connection.execute(
                    "SELECT status, stop_reason FROM dispense_sessions"
                ).fetchone()
            ),
            ("interrupted", "sensor_fault"),
        )

    def test_invalid_controller_output_fails_closed(self):
        inner = Controller(MOCK_CONFIG)
        invalid = InvalidAfterController(inner, raise_on_call=5)
        service, hardware, _, clock, _ = self.make_rig(controller=invalid)
        self.prepare_dispensing(service, hardware, clock)
        clock.advance(0.1)
        self.inject(hardware, clock, cup=True, pulses=20)

        result = self.run_tick(service)

        self.assertEqual(result.decision.state, ControlState.FAULT)
        self.assertEqual(result.service_fault, "invalid_controller_output")
        self.assertFalse(result.decision.pump_on)
        self.assertFalse(hardware.pump_is_on)

    def test_sensor_read_exception_stops_and_records_unknown_volume(self):
        service, hardware, _, clock, events = self.make_rig()
        self.prepare_dispensing(service, hardware, clock)
        clock.advance(0.1)
        hardware.set_read_exception(ConnectionError("sensor disconnected"))

        result = self.run_tick(service)

        self.assertEqual(result.decision.state, ControlState.FAULT)
        self.assertFalse(result.decision.pump_on)
        self.assertFalse(hardware.pump_is_on)
        self.assertEqual(result.persisted_record.stop_reason, StopReason.SENSOR_FAULT)
        self.assertIsNone(result.persisted_record.volume_ml)
        self.assertEqual(events[-1][0], "finish")
        self.assertNotEqual(hardware.watchdog_pulses[-1], clock.monotonic())

    def test_invalid_sensor_snapshot_is_converted_to_a_fail_closed_fault(self):
        service, hardware, _, clock, _ = self.make_rig()
        self.prepare_dispensing(service, hardware, clock)
        clock.advance(0.1)
        hardware.read_snapshot = lambda: None

        result = self.run_tick(service)

        self.assertEqual(result.decision.state, ControlState.FAULT)
        self.assertFalse(result.decision.pump_on)
        self.assertFalse(hardware.pump_is_on)
        self.assertEqual(result.persisted_record.stop_reason, StopReason.SENSOR_FAULT)
        self.assertIsNone(result.persisted_record.volume_ml)

    def test_emergency_stop_is_persisted_after_pump_off(self):
        service, hardware, _, clock, events = self.make_rig()
        self.prepare_dispensing(service, hardware, clock)
        clock.advance(0.1)
        self.inject(hardware, clock, cup=True, pulses=20)

        result = service.tick(emergency_stop=True)

        self.assertEqual(result.decision.state, ControlState.FAULT)
        self.assertEqual(result.persisted_record.stop_reason, StopReason.EMERGENCY_STOP)
        self.assertFalse(hardware.pump_is_on)
        off_index = max(
            i for i, event in enumerate(events)
            if event[0] == "pump" and event[2] is False
        )
        finish_index = next(i for i, event in enumerate(events) if event[0] == "finish")
        self.assertLess(off_index, finish_index)
        self.assertNotEqual(hardware.watchdog_pulses[-1], clock.monotonic())

    def test_blocked_sensor_acquisition_cannot_delay_emergency_pump_off(self):
        service, hardware, _, clock, events = self.make_rig(
            hardware_type=RecordingHardware
        )
        self.prepare_dispensing(service, hardware, clock)
        read_count_before_block = hardware.read_count
        hardware.block_reads = True
        sampler = threading.Thread(target=service.sample_hardware, daemon=True)
        sampler.start()
        self.assertTrue(hardware.read_entered.wait(timeout=1))

        result = service.tick(emergency_stop=True)
        read_count_before_sensor_release = hardware.read_count
        pump_off_before_sensor_release = not hardware.pump_is_on
        hardware.release_read.set()
        sampler.join(timeout=1)

        self.assertEqual(read_count_before_sensor_release, read_count_before_block + 1)
        self.assertTrue(pump_off_before_sensor_release)
        self.assertFalse(sampler.is_alive())
        self.assertEqual(result.persisted_record.stop_reason, StopReason.EMERGENCY_STOP)
        self.assertEqual(events[-1][0], "finish")

    def test_blocked_sensor_worker_uses_last_sample_then_stops_when_it_expires(self):
        service, hardware, _, clock, _ = self.make_rig()
        self.prepare_dispensing(service, hardware, clock)
        read_count_before_block = hardware.read_count
        hardware.block_reads = True
        sampler = threading.Thread(target=service.sample_hardware, daemon=True)
        sampler.start()
        self.assertTrue(hardware.read_entered.wait(timeout=1))

        clock.advance(MOCK_CONFIG.sensor_max_age_s + 0.1)
        result = service.tick()
        read_count_before_sensor_release = hardware.read_count
        pump_off_before_sensor_release = not hardware.pump_is_on
        hardware.release_read.set()
        sampler.join(timeout=1)

        self.assertEqual(read_count_before_sensor_release, read_count_before_block + 1)
        self.assertTrue(pump_off_before_sensor_release)
        self.assertFalse(sampler.is_alive())
        self.assertEqual(result.decision.state, ControlState.FAULT)
        self.assertEqual(result.persisted_record.stop_reason, StopReason.SENSOR_FAULT)
        self.assertIsNone(result.persisted_record.volume_ml)

    def test_finish_failure_occurs_after_stop_and_retries_identically(self):
        service, hardware, repository, clock, events = self.make_rig()
        self.prepare_dispensing(service, hardware, clock)
        repository.fail_after_finish_commit = True

        clock.advance(0.3)
        self.inject(hardware, clock, cup=True, level=MOCK_CONFIG.level_stop_cm, pulses=50)
        event_start = len(events)
        failed = self.run_tick(service)

        self.assertEqual(failed.decision.state, ControlState.FAULT)
        self.assertEqual(failed.service_fault, "database_finish_error")
        self.assertTrue(failed.pending_finalize)
        self.assertFalse(hardware.pump_is_on)
        stop_events = events[event_start:]
        off_index = max(
            i for i, event in enumerate(stop_events)
            if event[0] == "pump" and event[2] is False
        )
        finish_index = next(i for i, event in enumerate(stop_events) if event[0] == "finish")
        self.assertLess(off_index, finish_index)

        clock.advance(0.1)
        retried = self.run_tick(service)

        self.assertEqual(retried.decision.state, ControlState.FAULT)
        self.assertFalse(retried.pending_finalize)
        self.assertEqual(
            self.connection.execute(
                "SELECT COUNT(*) FROM dispense_sessions WHERE session_id=?",
                (SESSION_ID,),
            ).fetchone()[0],
            1,
        )
        self.assertEqual(
            self.connection.execute(
                "SELECT COUNT(*) FROM fault_events WHERE session_id=?",
                (SESSION_ID,),
            ).fetchone()[0],
            0,
        )
        self.assertEqual(repository.events[-1][0], "finish")
        self.assertNotEqual(hardware.watchdog_pulses[-1], clock.monotonic())
        finish_events = [event for event in events if event[0] == "finish"]
        self.assertEqual(len(finish_events), 2)
        self.assertEqual(finish_events[0], finish_events[1])


if __name__ == "__main__":
    unittest.main()
