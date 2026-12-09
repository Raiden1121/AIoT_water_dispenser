# LCD Flow Person Name Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Show the face database name, `裝水量`, and live mL together on the Pi LCD during one dispense session.

**Architecture:** Keep `live_recognize.py` as the session coordinator and `LcdDisplay` as the only framebuffer writer. Snapshot `RegisteredPerson.name` at handoff and pass it to each flow frame; update the existing SVG/PNG background for the fixed Chinese title.

**Tech Stack:** Python 3, OpenCV, NumPy, SVG rendered by `rsvg-convert`, `unittest`, Pi `fb_st7789v` RGB565 framebuffer.

**Spec:** `docs/superpowers/specs/2026-12-09-lcd-flow-person-name-design.md`

## Global Constraints

- Keep the 240×320 framebuffer dimensions, rotation, and RGB565 conversion.
- The displayed name comes from the loaded face database by `people.id`; the website DB is not a display dependency.
- Preserve the backend `estimated` measurement status, flow conversion, 20-second idle timer, and current journal behavior.
- Do not stage, commit, merge, or push; the user's existing worktree contains unrelated changes.
- Tell the user before a real water test; switch the Pi service only after water and drips have stopped.

## Review Focus

- A second person's handoff must use that person's name, never the previous name.
- A missing or blank name must not display stale identity.
- Long Latin names must fit within the LCD's 216-pixel text width.
- Raw pulse mode must keep its pulse unit while displaying the current person's name.
- A flow error or return to standby must not leave a person name in the subsequent session.

---

### Task 1: LCD flow frame

**Files:**
- Modify: `raspberry_pi/recognition/lcd_display.py`
- Modify: `raspberry_pi/recognition/assets/flow_240x320.svg`
- Modify: `raspberry_pi/recognition/assets/flow_estimated_240x320.svg`
- Regenerate: the two matching `.png` files using `rsvg-convert -w 240 -h 320`
- Test: `tests/test_lcd_display.py`

**Interfaces:**
- Produce: `LcdDisplay.show_flow_volume(volume_ml: float, *, estimated: bool = False, person_name: str | None = None) -> None`
- Produce: `LcdDisplay.show_flow_pulses(pulse_count: int, *, person_name: str | None = None) -> None`

- [x] Add tests that the estimated image's fixed title is `裝水量`, names alter rendered pixels, a missing name has a neutral fallback, and long names fit the display.
- [x] Run `.venv/bin/python -m unittest tests.test_lcd_display -v`; observed the expected missing keyword and old title failures.
- [x] Update the SVG layouts and render PNGs, then draw centered Latin names above the existing title with an adaptive font size.
- [x] Run `.venv/bin/python -m unittest tests.test_lcd_display -v` and inspect a 240×320 local preview.

### Task 2: Session name propagation and Pi acceptance

**Files:**
- Modify: `raspberry_pi/recognition/live_recognize.py`
- Modify: `tests/test_live_recognize.py`
- Modify: `raspberry_pi/recognition/README.md`

**Interfaces:**
- Consume: `RegisteredPerson.name` using the `RecognitionHandoff.person_id` already emitted by the gate.
- Consume: both `LcdDisplay` methods from Task 1.

- [x] Add tests for first 0 mL frame, later mL updates, raw pulse mode, and a new session after the previous one returns to standby; assert the correct name for each frame.
- [x] Run `.venv/bin/python -m unittest tests.test_live_recognize -v`; observed the expected missing name failures.
- [x] Capture the name at handoff, pass it to the flow frames, clear it on session completion, and document the visible behavior.
- [x] Run focused tests (71 passed), `.venv/bin/python -m py_compile raspberry_pi/recognition/lcd_display.py raspberry_pi/recognition/live_recognize.py`, and `git diff --check`.
- [x] With water stopped, back up and deploy only the changed recognition files/assets to the Pi, restart `aiot-recognition.service`, inspect status and journal, and request user visual confirmation of the no-water LCD frame.
- [ ] Tell the user before water testing; verify name and mL on the actual LCD and retain rollback copies if acceptance fails.

2026-12-09 部署紀錄：Pi 原版備份於 `/home/user/workspace/backup-lcd-name-rf63wskH`；服務於 00:48:51 CST 重啟後為 `active`，3 人／80 筆特徵載入成功。使用者已目視確認實體 LCD 清楚顯示「Raiden／裝水量／0 mL」；帶水驗收待使用者回報。
