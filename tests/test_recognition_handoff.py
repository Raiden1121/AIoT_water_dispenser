"""Behavioral tests for the PIR recognition handoff gate."""
from __future__ import annotations

import unittest

from raspberry_pi.recognition.recognition_handoff import (
    RecognitionHandoff,
    RecognitionHandoffGate,
)


class RecognitionHandoffGateTests(unittest.TestCase):
    def test_same_face_needs_two_matches_then_five_seconds_and_emits_once(self) -> None:
        gate = RecognitionHandoffGate(hold_seconds=5)

        self.assertIsNone(gate.observe(face_count=1, track_id=7, scored=True, person_id=12, now=1))
        self.assertIsNone(gate.observe(face_count=1, track_id=7, scored=False, person_id=None, now=2))
        self.assertIsNone(gate.observe(face_count=1, track_id=7, scored=True, person_id=12, now=3))
        self.assertIsNone(gate.observe(face_count=1, track_id=7, scored=False, person_id=None, now=7.99))
        self.assertEqual(
            gate.observe(face_count=1, track_id=7, scored=True, person_id=12, now=8),
            RecognitionHandoff(person_id=12, observed_monotonic=8),
        )
        self.assertTrue(gate.waiting_for_dispense)
        self.assertIsNone(gate.observe(face_count=1, track_id=7, scored=True, person_id=12, now=20))

    def test_invalid_face_or_identity_change_cancels_five_second_countdown(self) -> None:
        invalid_frames = (
            dict(face_count=0, track_id=None, scored=False, person_id=None),
            dict(face_count=2, track_id=None, scored=False, person_id=None),
            dict(face_count=1, track_id=4, scored=True, person_id=None),
            dict(face_count=1, track_id=5, scored=True, person_id=9),
            dict(face_count=1, track_id=4, scored=True, person_id=10),
        )
        for invalid in invalid_frames:
            with self.subTest(invalid=invalid):
                gate = RecognitionHandoffGate(hold_seconds=5)
                gate.observe(face_count=1, track_id=4, scored=True, person_id=9, now=0)
                gate.observe(face_count=1, track_id=4, scored=True, person_id=9, now=1)
                self.assertIsNone(gate.observe(now=3, **invalid))
                self.assertIsNone(gate.observe(face_count=1, track_id=4, scored=True, person_id=9, now=6))
                self.assertIsNone(gate.observe(face_count=1, track_id=4, scored=True, person_id=9, now=7))
                self.assertIsNone(gate.observe(face_count=1, track_id=4, scored=False, person_id=None, now=11))
                self.assertEqual(
                    gate.observe(face_count=1, track_id=4, scored=True, person_id=9, now=12),
                    RecognitionHandoff(person_id=9, observed_monotonic=12),
                )

    def test_resume_only_works_after_handoff_and_clears_candidate(self) -> None:
        gate = RecognitionHandoffGate(hold_seconds=5)
        self.assertFalse(gate.resume_after_dispense())
        gate.observe(face_count=1, track_id=1, scored=True, person_id=2, now=0)
        gate.observe(face_count=1, track_id=1, scored=True, person_id=2, now=1)
        gate.observe(face_count=1, track_id=1, scored=True, person_id=2, now=6)

        self.assertTrue(gate.resume_after_dispense())
        self.assertFalse(gate.waiting_for_dispense)
        self.assertFalse(gate.resume_after_dispense())
        self.assertIsNone(gate.observe(face_count=1, track_id=1, scored=True, person_id=2, now=7))
        self.assertIsNone(gate.observe(face_count=1, track_id=1, scored=True, person_id=2, now=8))
        self.assertEqual(
            gate.observe(face_count=1, track_id=1, scored=True, person_id=2, now=13),
            RecognitionHandoff(person_id=2, observed_monotonic=13),
        )

    def test_rejects_invalid_hold_time_and_frame_values(self) -> None:
        for hold in (0, -1, float("inf"), float("nan")):
            with self.subTest(hold=hold), self.assertRaises(ValueError):
                RecognitionHandoffGate(hold_seconds=hold)
        gate = RecognitionHandoffGate()
        invalid_frames = (
            dict(face_count=-1, track_id=None, scored=False, person_id=None, now=0),
            dict(face_count=1, track_id=0, scored=False, person_id=None, now=0),
            dict(face_count=1, track_id=1, scored=True, person_id=0, now=0),
            dict(face_count=1, track_id=1, scored=False, person_id=1, now=0),
            dict(face_count=1, track_id=1, scored=False, person_id=None, now=float("nan")),
        )
        for frame in invalid_frames:
            with self.subTest(frame=frame), self.assertRaises(ValueError):
                gate.observe(**frame)


if __name__ == "__main__":
    unittest.main()
