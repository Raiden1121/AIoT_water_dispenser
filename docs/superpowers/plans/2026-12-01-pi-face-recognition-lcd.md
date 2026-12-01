# Pi Cam Face Recognition on SPI LCD Implementation Plan

> **For agentic workers:** Implement task by task in the current checkout. The existing uncommitted Picamera2 changes are the baseline; do not discard them. Do not `git add`, commit, merge, or push without the user's request.

**Goal:** Show the Pi Cam feed with YuNet/SFace face boxes and names on the connected 240×320 LCD, while keeping existing Mac GUI and terminal modes.

**Architecture:** Extend `live_recognize.py` with an explicit LCD mode. Capture, orient, detect, and display within one process. Put framebuffer format and panel color handling in a small LCD module; reuse existing model, face store, tracking, thresholds, and observation contracts.

**Tech Stack:** Python 3, Picamera2, OpenCV YuNet/SFace, NumPy, Linux `/dev/fb0` RGB565.

**Spec:** [2026-12-01-pi-face-recognition-lcd-design.md](../specs/2026-12-01-pi-face-recognition-lcd-design.md)

## Global Constraints

- Preserve the two preexisting uncommitted changes in `raspberry_pi/recognition/live_recognize.py` and `README.md`.
- Manual launch only. Do not wire this mode into the pump, GPIO, API, or systemd.
- Keep the existing face database read only and never copy private data into the repository.
- The Pi framebuffer is currently `fb_st7789v`, 240×320, 16 bpp, at 32 MHz; reject mismatched geometry/format rather than writing blindly.
- Stop `/tmp/pi_cam_lcd_preview.py` before opening Picamera2 in recognition mode; do not run two camera owners.
- Do not claim physical recognition works until the user confirms the LCD result with known, unknown, and multi-face scenes.

## Review Focus

1. Camera frame orientation: the same transformed frame must feed detection and LCD, so faces are upright both to YuNet and on screen.
2. Channel order: Picamera2 `RGB888` is treated as OpenCV BGR in the existing source; LCD conversion must preserve observed physical red/green/blue.
3. Stale identity: no-face, multiple-face, and camera failure must not show the last single known name as current.
4. Framebuffer mismatch or write failure: exit with a useful error and release the camera.
5. Existing CLI modes: default GUI and `--headless` must retain their behavior.

## File Responsibilities

| File | Responsibility |
| --- | --- |
| `raspberry_pi/recognition/lcd_display.py` | Pi camera orientation, RGB565 encoding, simple LCD overlay, framebuffer validation/write/close |
| `raspberry_pi/recognition/live_recognize.py` | CLI selection, reuse of recognition loop, LCD mode lifecycle and face/status handoff |
| `tests/test_lcd_display.py` | Pixel/orientation/geometry/overlay checks with synthetic frames and fake files |
| `tests/test_live_recognize.py` | LCD CLI/lifecycle/error regression checks alongside existing recognition tests |
| `raspberry_pi/recognition/README.md` | Pi launch/stop commands and observed hardware limitations |

### Task 1: LCD frame preparation and framebuffer writer

**Produces:** `orient_pi_frame(frame_bgr: np.ndarray) -> np.ndarray`; `encode_st7789v_rgb565(frame_bgr: np.ndarray) -> bytes`; `LcdDisplay` with `show(frame_bgr, faces, status)` and `close()`.

- [ ] Add synthetic orientation test with distinguishable corners and RGB565 tests for red, green, blue, white, and black. Add framebuffer geometry/format rejection and write-length tests in `tests/test_lcd_display.py`.
- [ ] Run `.venv/bin/python -m unittest tests.test_lcd_display -v`; expect failures because the new module does not exist.
- [ ] Implement only the functions and writer needed by these tests, using the measured 240×320/16-bpp ST7789V-compatible profile and the proven rotation, mirror, inversion, and red/blue compensation.
- [ ] Run the focused test again; expect all new cases to pass.

### Task 2: Reuse recognizer in LCD mode

**Consumes:** Task 1's `LcdDisplay` and `orient_pi_frame`. **Produces:** `--lcd` manual mode with Picamera2; existing GUI and `--headless` remain available.

- [ ] Add CLI/lifecycle tests: `--lcd` requires `--camera-backend picamera2`, conflicts with `--headless`; one oriented frame reaches detector and LCD; no-face/multiple-face do not pass a stale known label; error releases camera and display.
- [ ] Run `.venv/bin/python -m unittest tests.test_live_recognize -v`; expect the new cases to fail for missing LCD behavior.
- [ ] Extend `live_recognize.py` with LCD mode, hand scaled boxes and short labels to `LcdDisplay`, keep screen updates out of the recognition decision path, and close resources in `finally`.
- [ ] Run `.venv/bin/python -m unittest tests.test_lcd_display tests.test_live_recognize -v`; expect all focused cases to pass. Run `python -m compileall` on touched modules and tests.

### Task 3: Pi deployment and physical acceptance

**Consumes:** Task 2's working CLI. **Produces:** deployed manual LCD recognizer and a runbook with measured results.

- [ ] Update `README.md` with `--camera-backend picamera2 --lcd`, stop procedure, and the separation from water control. Preserve the user's existing README changes.
- [ ] Check the local diff and run focused tests; back up Pi's old `live_recognize.py`, copy only required source files, and verify Pi import/model/DB loading before touching the preview process.
- [ ] Stop only the known temporary preview PID, start LCD recognition manually, and inspect stdout/stderr plus process state. Check no-face frame and ask the user to verify known, unknown, multi-face, color, orientation, readability, and tearing on the real LCD.
- [ ] Record exact observed behavior and startup/stop commands. If the Pi rejects the mode or performance is inadequate, fix the first concrete fault, rerun focused tests, and repeat the physical check. Do not report unobserved scenarios as accepted.

## Verification

- Local: `.venv/bin/python -m unittest tests.test_lcd_display tests.test_live_recognize -v` and compile touched Python files.
- Pi: import/models/DB check; a running process with frames delivered to `/dev/fb0`; user visual confirmation for known, unknown, multi-face, orientation, color, and refresh quality.
- Repository: `git diff --check` and `git status --short`, preserving earlier uncommitted edits and leaving all changes uncommitted.
