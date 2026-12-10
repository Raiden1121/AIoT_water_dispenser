# LCD Water QR Carousel Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** After 7 seconds without new flow pulses, finish and queue a measured water record, show its name/mL/website QR for 15 seconds, then alternate the standby drop and generic QR every 10 seconds while preserving PIR wake.

**Architecture:** Keep `live_recognize.py` as the single session coordinator and `LcdDisplay` as the framebuffer owner. Add a small pure LCD schedule for deterministic screen timing; reuse `FlowIdleTimer`, `FlowRecordSession`, `WaterRecordReporter`, and existing calibration. Generate QR with the installed OpenCV encoder and fixed Chinese background assets.

**Tech Stack:** Python 3, OpenCV, NumPy, `rsvg-convert`, `unittest`, Pi `fb_st7789v` RGB565 framebuffer, systemd.

**Spec:** `docs/superpowers/specs/2026-12-09-lcd-water-qr-carousel-design.md`

## Global Constraints

- Existing 240×320, RGB565, 180° display direction, PIR low-then-high arming, face identity, and mL calibration stay intact.
- Only mL sessions with pulses finish after 7 seconds idle. Zero-pulse and raw-pulse paths retain 20 seconds and do not show a measured completion QR.
- Completion QR holds 15 seconds; standby alternates drop 10 seconds and generic QR 10 seconds; a valid PIR wake during standby opens recognition immediately.
- QR encodes only the same-Wi-Fi protected `/dashboard` URL, with no identity or auth token; absent/bad URL or QR generation must not stop flow measurement.
- The existing reporter queues the record at completion; the LCD must not claim successful database delivery. Report mode `off` remains possible.
- Do not stage, commit, merge, or push. Do not reboot or shut down Pi. Back up changed Pi files and switch the service only after water and drips stop; tell the user before a real water test.

## Review Focus

- A pulse at 6.9 seconds restarts the 7-second idle countdown; a pulse after completion cannot mutate or duplicate the finished record (Task 3 tests).
- A recognized person with zero pulses shows neither an `已裝 0 mL` QR nor an uploaded record and returns after 20 seconds (Task 3 tests).
- A malformed URL or OpenCV encoder failure leaves PIR/flow usable and never draws a stale or invalid QR (Task 2 tests).
- A new person's session cannot inherit the previous person's name or volume on either standby screen (Task 3 tests).
- PIR wake during standby QR starts recognition on the same polling cycle; result QR stays for its full 15 seconds (Task 3 tests).

---

### Task 1: LCD screen timing

**Files:**
- Create: `raspberry_pi/recognition/lcd_qr_schedule.py`
- Create: `tests/test_lcd_qr_schedule.py`

**Interfaces:**
- Produce: `LcdQrSchedule(started_at: float)` with `enter_summary(now: float) -> None`, `enter_standby(now: float) -> None`, and `screen(now: float) -> Literal["summary", "standby_drop", "standby_qr"]`.
- `enter_summary` makes `summary` visible for `[now, now+15)`, then starts drop at `now+15`; standby alternates on 10-second boundaries. `enter_standby` restarts drop at `now`. Reject invalid/nonmonotonic times.

- [x] Write tests for exact 15/10/10 boundaries, standby reset, and invalid time input.
- [x] Run `.venv/bin/python -m unittest tests.test_lcd_qr_schedule -v`; observed the missing module failure.
- [x] Implement the pure schedule with no hardware imports.
- [x] Run the focused test; all cases passed.

### Task 2: LCD completion and generic QR rendering

**Files:**
- Modify: `raspberry_pi/recognition/lcd_display.py`
- Create: `raspberry_pi/recognition/assets/flow_complete_240x320.svg` and matching `.png`
- Create: `raspberry_pi/recognition/assets/standby_qr_240x320.svg` and matching `.png`
- Modify: `tests/test_lcd_display.py`

**Interfaces:**
- Produce: `LcdDisplay(..., dashboard_url: str | None = None)`; `has_dashboard_qr: bool`; `show_flow_completion(volume_ml: float, *, person_name: str | None = None) -> None`; `show_standby_qr() -> None`.
- `dashboard_url` accepts an HTTPS `/dashboard` URL without credentials, query, or fragment. QR encoder output receives a 4-module white quiet zone and is scaled by an integer factor into the 240×320 card. Missing/invalid URL or encoder failure yields `has_dashboard_qr=False` and a usable non-QR display fallback.

- [x] Add tests for valid QR pixels and framebuffer size/orientation, readable name/mL regions, long/blank names, missing/bad URL, and encoder failure fallback.
- [x] Run `.venv/bin/python -m unittest tests.test_lcd_display -v`; observed the missing-method failures.
- [x] Add the two fixed Chinese layouts, render PNGs with `rsvg-convert -w 240 -h 320`, and implement the two `LcdDisplay` methods using OpenCV's installed QR encoder.
- [x] Run focused LCD tests and inspect generated 240×320 previews; no clipping or QR white-border loss observed.

### Task 3: Recognition flow, PIR, service and deployment

**Files:**
- Modify: `raspberry_pi/recognition/live_recognize.py`
- Modify: `raspberry_pi/recognition/systemd/aiot-recognition.service`
- Modify: `raspberry_pi/recognition/README.md`
- Modify: `tests/test_live_recognize.py`
- Modify: `docs/superpowers/specs/2026-12-09-lcd-water-qr-carousel-design.md` only to mark the verified status.

**Interfaces:**
- Consume Task 1 schedule and Task 2 display methods.
- Add optional `--dashboard-url` to `parse_args()`. Keep the current 20-second `FlowIdleTimer` for zero/raw modes; use a second `FlowIdleTimer(..., timeout_seconds=7.0)` for mL sessions after a pulse.

- [x] Add focused fake-clock/fake-PIR tests for 7-second finish and one reporter enqueue; a new pulse before 7 seconds; late pulse after finish; zero-pulse 20 seconds; raw-pulse 20 seconds; result hold 15 seconds; standby 10/10 switching; PIR wake from QR; name clearing and reporter `off`.
- [x] Run `.venv/bin/python -m unittest tests.test_live_recognize -v`; observed new assertions fail before implementation.
- [x] Add coordinator state and `--dashboard-url`, update the systemd unit to the current Caddy `/dashboard` URL, and document the same-Wi-Fi/certificate requirement and 7-second boundary. On PIR wake, replace the standby QR with a recognition-starting frame before camera capture.
- [x] Run focused tests (65 passed), `.venv/bin/python -m py_compile raspberry_pi/recognition/*.py`, and `git diff --check`; no unrelated changes found.
- [x] Check Pi reachability and current service/Caddy URL read-only. After user confirmed water stopped, back up old service and Python files, deploy staged files, restart only `aiot-recognition.service`, verify `ActiveState=active`, `NRestarts=0`, framebuffer QR decoding and 10/10 switching; user confirmed dry PIR wake and carousel. Rollback was prepared but not needed.
- [ ] Tell the user before a real water test. Have them verify cup amount vs displayed mL, 7-second result QR, 15-second return, same-Wi-Fi phone scan/login, and eventual website/database record; mark unobserved physical checks pending.
