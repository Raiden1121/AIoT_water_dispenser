# Pi PIR Face Recognition and Flow Display Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [x]`) syntax for tracking. Do not commit, stage, merge, or push without an explicit user request.

**Goal:** 開機顯示待機圖，PIR 喚醒辨識；穩定辨識一位已註冊者後關閉相機，LCD 隨已校正的 YF-S401 脈波顯示本次出水 mL。

**Architecture:** 延伸現有 `live_recognize.py` 單一程序，保留 `PirInput`、`RecognitionHandoffGate`、`LcdDisplay` 的責任。新增獨立 GPIO 脈波輸入、純計算本次水量、LCD 計量畫面；不將 Mock 的 `ControlService` 當成真機泵控制。

**Tech Stack:** Python 3、`gpiozero`、OpenCV／NumPy、`tomllib`、`unittest`、Pi 5 framebuffer、systemd。

**Spec:** [2026-12-08-pi-pir-face-flow-display-design.md](../specs/2026-12-08-pi-pir-face-flow-display-design.md)

## Global Constraints

- PIR 是喚醒訊號，並不授權啟泵；此階段完全不控制水泵。
- 人臉成功條件沿用現有單人、已註冊、兩次有效比對後保持 Pi 服務設定的 3 秒；Unknown、多人、無臉不交接。
- 未量測 Pi 端電位前不可把 PIR OUT 或 YF-S401 脈波線當作已安全；未校正前不得標示實際 mL，也不得啟用完整開機服務。
- 現有待機圖、相機方向、人臉資料庫唯讀、`handoff_sink` 與不帶 `--flow-gpio` 的 CLI 行為需保留。
- 只有 `SIGUSR1` 手動結束本次計量並恢復待機；另一台裝置的泵控制及結束事件不在本計畫。
- 所有現有未提交檔案保留；不執行 `git add`、commit、merge 或 push。

## File Map

- Create `raspberry_pi/recognition/flow_measurement.py`: 校正設定讀取與本次脈波換算；不匯入 GPIO 或 LCD。
- Create `raspberry_pi/recognition/flow_pulse.py`: Pi GPIO5 邊緣計數適配器；提供單調累積快照與 `close()`。
- Create `raspberry_pi/recognition/measure_flow_pulses.py`: 校正前只記錄原始脈波的診斷 CLI。
- Create `raspberry_pi/recognition/assets/flow_240x320.svg` and `.png`: 固定「裝水量」畫面素材；數字由 `LcdDisplay` 動態畫出。
- Modify `raspberry_pi/recognition/lcd_display.py`: `show_flow_volume()` 與量測故障畫面；沿用 RGB565、方向及 framebuffer 寫入。
- Modify `raspberry_pi/recognition/live_recognize.py`: 選配流量模式、交接後計量、手動恢復與清理。
- Create `raspberry_pi/recognition/flow.example.toml`; ignore local `flow.toml` in `.gitignore`: 本機 GPIO 與校正值。
- Modify `raspberry_pi/recognition/systemd/aiot-recognition.service`, `raspberry_pi/recognition/README.md`: 啟動參數與安全／部署說明。
- Create/modify focused `tests/test_flow_measurement.py`, `tests/test_flow_pulse.py`, `tests/test_lcd_display.py`, `tests/test_live_recognize.py`.

## Review Focus

1. GPIO 回呼與主迴圈同時讀計數：快照必須是整數且不丟失已收到的邊緣；Task 2 測試。
2. 使用者在辨識前已有流量：本次水量必須從交接當下的基準開始；Task 1、4 測試。
3. 計數器倒退、無效配置、無效讀值：不可顯示有效 mL；Task 1、4 測試。
4. `SIGUSR1` 太早或重複到達：只能在計量中結束本次，下一輪不得被舊訊號跳過；Task 4 測試。
5. 服務重啟且 PIR 仍高：不可沿用上次脈波基準或舊 LCD 數字；Task 4 測試與 Pi 實測。

---

### Task 1: 校正設定與本次流量計算

**Files:** Create `flow_measurement.py`, `flow.example.toml`; modify `.gitignore`; test `tests/test_flow_measurement.py`.

**Interfaces:** `FlowConfig.from_toml(path: Path) -> FlowConfig` exposes `gpio: int` and `pulses_per_liter: float`; `FlowSession(start_pulses: int, pulses_per_liter: float)` exposes `volume_ml(total_pulses: int) -> float`. Diagnostic mode needs no config.

- [x] Test valid measured setting and reject absent/false `calibration_confirmed`, zero/non-finite coefficient, boolean/negative GPIO, missing file; run `.venv/bin/python -m unittest discover -s tests -p 'test_flow_measurement.py' -v` and confirm failure first.
- [x] Implement strict TOML validation. Example contains `calibration_confirmed = false`, `gpio = 5`, and commented coefficient; local `flow.toml` is ignored and never populated with a Mock value.
- [x] Test `start_pulses=100`, `K=500`, `total=125` gives 50 mL; repeated 125 stays 50; 99 raises a measurement fault; run failing test, implement, then rerun to pass. These numbers are test fixtures, not device calibration.

### Task 2: GPIO 脈波輸入與原始計數診斷

**Files:** Create `flow_pulse.py`, `measure_flow_pulses.py`; test `tests/test_flow_pulse.py`.

**Interfaces:** `FlowPulseCounter(gpio: int)` registers one active high rising edge callback; `total_pulses() -> int` returns a lock-protected cumulative count; `close() -> None` releases GPIO. Diagnostic CLI accepts BCM pin (default 5), prints timestamp and cumulative count while running, and never displays mL or touches the pump.

- [x] With a fake `gpiozero.DigitalInputDevice`, test GPIO pin and pull configuration, exactly one count per rising callback, stable snapshots, invalid GPIO initialization, and close. Run `.venv/bin/python -m unittest discover -s tests -p 'test_flow_pulse.py' -v` first for expected failure.
- [x] Implement callback counter with `threading.Lock`; do not count polling iterations or reset the global count on session changes. Close the device on normal exit and error.
- [x] Add diagnostic CLI that reports pulse count and elapsed time; verify `--help` locally. Real Pi callback throughput, idle noise and polarity remain hardware checks, not unit-test claims.

### Task 3: LCD 計量畫面

**Files:** Create `assets/flow_240x320.svg` and `.png`; modify `lcd_display.py`; test `tests/test_lcd_display.py`.

**Interfaces:** `LcdDisplay.show_flow_volume(volume_ml: float) -> None`; `LcdDisplay.show_flow_error(message: str = "Flow error") -> None`. The fixed Chinese heading is in the PNG; numeric value and `mL` are drawn at runtime.

- [x] Test asset size 240×320, full framebuffer write, existing 180°/RGB565 transform, visibly different encoding for 0 and 50 mL, and rejection of negative/non-finite values. Run focused LCD tests first for expected failure.
- [x] Add artwork and display methods using current framebuffer writer; use a legible precision supported by the final calibration, initially integer mL. Error screen must not retain a previous valid numeric frame.
- [x] Rerun `.venv/bin/python -m unittest discover -s tests -p 'test_lcd_display.py' -v`, inspect generated PNG locally, and confirm existing standby/camera rendering tests still pass.

### Task 4: 辨識交接與計量狀態

**Files:** Modify `live_recognize.py`; test `tests/test_live_recognize.py`.

**Interfaces:** `--flow-config /path/to/flow.toml` enables calibrated mode only with `--pir-gpio` and `--lcd`; config supplies GPIO5 and coefficient. Existing `main(..., observation_sink=..., handoff_sink=...)` signature and callback semantics remain.

- [x] Add failing tests with fake PIR, camera, counter and LCD: initial standby; PIR triggers one camera; valid handoff snapshots baseline, releases camera, displays 0 mL then increased mL; high PIR does not reopen camera while measuring.
- [x] Add failing tests for no face/Unknown/multiple faces, pre-handoff pulses excluded, flow read fault displays error without valid mL, early/repeated `SIGUSR1`, reset baseline on next session, and cleanup on exit.
- [x] Implement flow initialization before processing events, reject incomplete mode arguments, use the existing handoff point for baseline, sample cumulative pulses in the existing wait loop, update LCD only when mL changes, and keep error state from returning to recognition without explicit service restart.
- [x] Run `.venv/bin/python -m unittest discover -s tests -p 'test_live_recognize.py' -v`, then the same discovery command for `test_recognition_handoff.py` and `test_pir_wake.py`; verify old no-flow mode still shows `Waiting for water stop` and still works.

### Task 5: 啟動設定與文件

**Files:** Modify `systemd/aiot-recognition.service`, `README.md`; test focused CLI/help and unit syntax.

- [x] Update unit to pass `--flow-config /home/user/workspace/aiot-recognition/flow.toml`; keep `aiot-standby.service` ordered before recognition. Document installation, diagnostic pulses, calibration sheet, config, `SIGUSR1`, errors and rollback.
- [x] Validate `python -m compileall`, CLI `--help`, `systemd-analyze verify` where available, focused tests, and `git diff --check`; inspect final diff for no pump command or private biometric data.
- [x] Prepare deployment archive excluding local private DB and calibration config; compare source and Pi hashes after transfer. Do not enable recognition service yet.

### Task 6: Pi 電氣、校正及實體驗收

**Files:** Update `docs/hardware.md`, `docs/wiring.md`, `docs/calibration-protocol.md` only with actual observations; local Pi `flow.toml`; no source commit.

- [ ] User/technician checks actual HTML-based wiring: YF yellow → 10 kΩ/10 kΩ divider → Pin 29/GPIO5, and PIR OUT → Pin 13/GPIO27. With GPIO inputs disconnected, measure Pi-side node voltages through startup, idle and active states. Record instrument and readings; only reconnect when safe and readable.
- [ ] Run raw pulse diagnostic on Pi. With the real water path, record calibration and independent verification samples per `docs/calibration-protocol.md`; calculate and enter measured `pulses_per_liter`. If pulses are noisy, missed, outside valid range or unavailable, stop at diagnosis; do not display an actual mL claim.
- [ ] After PIR returns low when idle and both input voltages and flow calibration pass, install and manually run recognition service. User physically confirms standby → PIR wake → stable face handoff → camera off → 0 mL → increasing mL → manual return to standby, and compares displayed result with an independent measured volume.
- [ ] Only after manual acceptance, `enable` recognition service, reboot once, check service logs and user-observed LCD behavior. If checks fail, disable recognition service and leave the already working boot standby service enabled.

## Acceptance boundary

Tasks 1–5 produce and verify software. Task 6 requires actual electrical measurements, flow calibration and physical LCD observation; until those succeed, the code can be staged but the complete feature cannot be claimed operational or enabled unattended.

## 2026-12-08 執行紀錄

- Task 1–5 已完成：本機針對流量換算、GPIO 計數、LCD、辨識交接、PIR 與開機待機共執行 62 個測試，全部通過；`compileall`、CLI `--help`、`git diff --check` 通過。
- 新版檔案已暫存於 Pi `/home/user/workspace/aiot-recognition`，上傳封裝檔的 SHA-256 在兩端相同；Pi Python 3.13.5 的 `py_compile`、CLI `--help`、`systemd-analyze verify` 通過。新的 systemd unit 已載入，但 `aiot-recognition.service` 仍為 `disabled`／`inactive`；`aiot-standby.service` 仍 `enabled`。
- Pi 上沒有 `flow.toml`。用未校正範例設定呼叫程式時，它在開啟 GPIO 前明確拒絕顯示 mL；沒有執行 Pi 的流量計數診斷、相機辨識或帶水測試。
- Task 6 待實物量測與使用者現場確認。此階段不能宣稱 PIR 自動喚醒或實際 mL 已在真機運作。

### 使用者追加指示與實作裁定

- 使用者已要求「不用管電，直接實作」，覆蓋原先等待電壓量測才啟用服務的順序；沒有三用電表、沒有電壓讀值，這項風險仍存在，不能標成已驗收。
- Ruling: 為了讓 PIR → 人臉 → 流量階段能先實際執行，新增 `--flow-raw-gpio 5`。未校正時 LCD 顯示原始脈波與 `NOT CALIBRATED`，不假造 `pulses_per_liter` 或實際 mL；未來用實測係數切回 `--flow-config`。若 GPIO 接線或電位不符，Pi GPIO 有受損風險；若 PIR 閒置仍維持高位，相機可能持續開啟。
- Task 6 的電氣量測、流量校正與實體 mL 驗收仍未完成。原計畫的「完整功能驗收」條件沒有改寫成已通過。

### PIR 無人誤喚醒診斷與修正

- 使用者回報無人在 PIR 前方，服務仍開啟相機。Pi 服務於 14:33:16 啟動，14:33:55 記錄人臉交接；14:36:33–14:37:01 對 GPIO27 每 2 秒取樣，全部為高位，且手動恢復後再次辨識交接。因此現有程式把持續高位當作新動作；無人時為何高位仍需檢查 PIR 實物與環境，不能從數位讀值推定電壓或判斷感測器故障。
- Ruling: Pi unit 使用 `--pir-arm-low-seconds 3`，啟動與 `SIGUSR1` 後先觀察連續 3 秒低位，才接收下一次高位。這能排除殘留高位造成的立即喚醒，但無法辨識之後的 PIR 高位是否真由人造成；若 PIR 無人時仍自行跳高，仍須調整感測器或接線。這 3 秒與人臉保持時間是不同條件。
- 使用者確認曾看到 `NOT CALIBRATED / PULSES` 畫面；目前無法實際出水，所以 YF-S401 的脈波變化、實際 mL 與誤差仍未驗收。
- 使用者於真機試走後要求縮短辨識等待，選定「已註冊單人臉維持 3 秒」；Pi unit 將 `--recognized-hold-seconds` 從 5 改成 3，不以 PIR 高位或任意人臉直接交接。
- 14:47:30 重啟後，Pi 服務保持 `enabled`／`active`，`ExecStart` 確認同時帶入 `--pir-arm-low-seconds 3 --recognized-hold-seconds 3 --flow-raw-gpio 5`。14:47:52 日誌記錄已註冊人臉交接，使用者在現場確認約 3 秒後切至脈波畫面且速度可接受。
- 測試後以 `SIGUSR1` 清除本次計量狀態；14:49:26 服務仍 `active`、相機裝置無占用。當時 GPIO27 為高位，相機未因殘留高位立即重開。沒有取得使用者對這次重設後 LCD 畫面的再次目視確認。
- 最終本機驗證使用專案 `.venv/bin/python -m unittest` 執行流量、LCD、辨識、PIR、開機待機共 63 個測試，全部通過；`compileall` 與 `git diff --check` 通過。
