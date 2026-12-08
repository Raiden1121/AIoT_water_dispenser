# Pi Flow Idle Return Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking. Do not stage, commit, merge, or push without an explicit user request.

**Goal:** 辨識交接後，連續 60 秒沒有新流量脈波即清除本次計量並顯示待機圖。

**Architecture:** 維持 `live_recognize.py` 單一程序管理 GPIO、相機和 LCD。新增純邏輯 `FlowIdleTimer`，以單調時間與累積脈波判斷閒置；逾時沿用現有 `SIGUSR1` 的恢復路徑。

**Tech Stack:** Python 3、`unittest`、既有 gpiozero 計數器與 Pi framebuffer。

**Spec:** [2026-12-08-pi-flow-idle-return-design.md](../specs/2026-12-08-pi-flow-idle-return-design.md)

## Global Constraints

- 閒置上限固定 60 秒；辨識交接時開始，任何**增加**的累積脈波重新計時，相同讀值不重新計時；到期判斷使用 `time.monotonic()`。
- 只對 `--flow-raw-gpio` 和 `--flow-config` 啟用；無流量參數的舊展示模式維持手動返回。流量錯誤維持 `Flow error`，不可被逾時清除。
- 逾時與 `SIGUSR1` 共用恢復路徑：清除本次流量基準、畫面快取及計時器，重建 `PirWakeTimer`，顯示既有待機圖；不得開泵或改變人臉成功條件。
- 不把未校正脈波標成 mL；保留目前 Pi 的 `--pir-arm-low-seconds 3` 和已註冊單人臉保持 3 秒設定。
- 保留工作樹現有未提交變更；不執行 `git add`、commit、merge、push。

## File Map

- Create `raspberry_pi/recognition/flow_idle.py`: 純計時狀態，沒有 GPIO、LCD 或相機依賴。
- Create `tests/test_flow_idle.py`: 時間與脈波邊界測試。
- Modify `raspberry_pi/recognition/live_recognize.py`: 在交接時建立計時器，量測讀值後更新它，逾時走既有重設路徑。
- Modify `tests/test_live_recognize.py`: raw 與 calibrated 模式的逾時／故障／手動恢復整合測試。
- Modify `raspberry_pi/recognition/README.md`: 記載 60 秒規則、手動重設命令和部署驗證。
- Modify this plan only for執行紀錄；既有 systemd unit 不需要改參數。

## Review Focus

- 交接後沒有任何脈波：第 60 秒返回待機；第 59.9 秒仍留在流量畫面。
- 正好到期時收到新脈波：先記錄新脈波並重設計時，不誤判閒置。
- 重複讀到同一累積值：不可延後待機時間；計數倒退要進入現有流量錯誤路徑。
- `SIGUSR1` 提前返回後再進入下一次量測：必須建立新的基準與 60 秒計時器，不能沿用上一輪。
- 流量讀取故障：保留 `Flow error`，逾時不清除；PIR 高位在量測與重設時不可直接重開相機。

---

### Task 1: 純流量閒置計時

**Files:** Create `raspberry_pi/recognition/flow_idle.py`, `tests/test_flow_idle.py`.

**Interfaces:** `FlowIdleTimer(start_pulses: int, started_at: float, timeout_seconds: float = 60.0)`；`observe(total_pulses: int, now: float) -> bool` 回傳是否到期。輸入累積值不可倒退，時間須有限且不可倒退；無效輸入丟 `FlowMeasurementError`。新脈波優先於同一觀測時刻的到期判斷。

- [x] **Step 1:** 先寫 `test_flow_idle.py`：59.9/60 秒、從零開始、脈波後重算、同值不延後、剛好 60 秒的新脈波、計數／時間無效與倒退。
- [x] **Step 2:** 執行 `.venv/bin/python -m unittest -q tests.test_flow_idle`，確認新測試先失敗。
- [x] **Step 3:** 實作上述 `FlowIdleTimer`，僅保留上次脈波數、上次新脈波時間與上次觀測時間；使用既有 `FlowMeasurementError`。
- [x] **Step 4:** 重跑同一測試，確認全部通過。

### Task 2: 接入辨識交接與返回待機

**Files:** Modify `raspberry_pi/recognition/live_recognize.py`, `tests/test_live_recognize.py`.

**Interfaces:** 消費 `FlowIdleTimer.observe(total_pulses, now)`；不新增 CLI 或變更 `main()` 與 `handoff_sink` 簽名。

- [x] **Step 1:** 先加整合測試：raw 與 calibrated 模式無脈波滿 60 秒觸發待機；新脈波延後返回；手動返回仍有效；故障不自動恢復；再次辨識取得新基準；量測期間 PIR 高位不開相機；無流量參數的舊展示模式不自動返回。
- [x] **Step 2:** 執行 `.venv/bin/python -m unittest -q tests.test_live_recognize.LiveRecognitionTests.test_flow_modes_return_to_standby_after_sixty_seconds_without_pulses`，確認 raw 與 calibrated 新案例先因未回待機而失敗。
- [x] **Step 3:** 在流量基準建立成功時建立 `FlowIdleTimer`；每次讀值後在同一分支更新計時器；到期設 `resume_requested` 並讓現有恢復分支執行；恢復時清除計時器，故障時保持錯誤狀態。
- [x] **Step 4:** 重跑 `.venv/bin/python -m unittest -q tests.test_live_recognize tests.test_flow_idle tests.test_flow_measurement tests.test_flow_pulse tests.test_pir_wake tests.test_lcd_display tests.test_standby_on_boot`，確認全部通過；執行 `.venv/bin/python -m compileall -q raspberry_pi/recognition`、`git diff --check`。

### Task 3: 文件、Pi 部署與現場驗證

**Files:** Modify `raspberry_pi/recognition/README.md`; update this plan with observed results.

- [x] **Step 1:** 文件寫明「交接起算／最後新脈波重算 60 秒」、手動 `SIGUSR1` 返回方式、raw 模式仍不是 mL，以及雜訊脈波會延後返回。
- [x] **Step 2:** 建立排除人臉 DB 和本機 `flow.toml` 的部署封裝，驗證本機與 Pi SHA-256 一致；備份 Pi 現有程式後覆蓋新檔。Pi 上執行 `py_compile`，重新啟動 `aiot-recognition.service`，確認 `active`、`enabled`、待機 framebuffer、相機未占用與 GPIO27 狀態。2026-12-08 15:32 觀測到 GPIO27 持續高位；PIR 尚無法喚醒相機。
- [ ] **Step 3:** 由使用者走完 PIR → 已註冊人臉 → PULSES 畫面；不出水等候約 60 秒，目視確認待機。若目前仍不能出水，將「新脈波延後計時」標為僅經自動測試驗證，不宣稱真機流量驗收。

## Acceptance Boundary

本機測試與 Pi 部署只能證明軟體路徑。使用者對 LCD 的現場目視、實際水流脈波、mL 校正、PIR 實際電位與新接線安全性各自保留證據界線。
