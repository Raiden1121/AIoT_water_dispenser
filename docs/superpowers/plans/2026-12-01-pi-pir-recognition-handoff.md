# Pi PIR Recognition Handoff Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** PIR 喚醒後，單一已註冊者穩定辨識 5 秒便關閉相機；手動模擬出水結束後才重新接受 PIR 喚醒。

**Architecture:** 在現有 `live_recognize.py` 相機擁有者內加入純狀態邏輯，保留現有 PIR、LCD 與身分觀測管線。Pi CLI 用 `SIGUSR1` 作為暫時的恢復事件；未來可由出水服務改接同一狀態入口。本次不連接水泵。

**Tech Stack:** Python 3、Picamera2、OpenCV YuNet／SFace、gpiozero、unittest、Linux signal。

**Spec:** `docs/superpowers/specs/2026-12-01-pi-pir-recognition-handoff-design.md`

## Global Constraints

- 只在 `--pir-gpio` 模式加入辨識暫停；未加該選項時維持原本持續辨識。
- 身分候選以單臉、同一 face track、同一 `people.id` 的連續兩次有效 SFace 比對確認，確認後再維持 5 秒；無臉、多人、Unknown、換臉或換身分取消計時。
- 暫停後即使 PIR 持續高電位，相機也必須關閉；恢復事件只在暫停狀態有效。
- 相機關閉時清除即時身分觀測；辨識完成事件不得作為出水授權。
- 保留現有未提交的 LCD／PIR 變更；不得提交、推送或啟動水泵。

## Review Focus

- PIR 常高：完成辨識後仍須關閉相機並保持等待；Task 2 測試。
- 提前的 SIGUSR1：不可讓稍後的等待狀態立刻自動解除；Task 2 測試。
- 多人／Unknown／換人：不可產生辨識完成事件；Task 1 測試。
- 相機釋放或回呼失敗：程序須退出且釋放其餘資源；Task 2 測試。
- 舊模式：沒有 PIR 選項時不安裝 SIGUSR1 處理器、不改相機生命週期；Task 2 測試。

---

### Task 1: 純辨識交接狀態

**Files:**
- Create: `raspberry_pi/recognition/recognition_handoff.py`
- Create: `tests/test_recognition_handoff.py`

**Interfaces:**
- Produce: `RecognitionHandoff(person_id: int, observed_monotonic: float)` 不可變事件。
- Produce: `RecognitionHandoffGate(hold_seconds: float = 5.0)`，`waiting_for_dispense: bool`，`observe(*, face_count: int, track_id: int | None, scored: bool, person_id: int | None, now: float) -> RecognitionHandoff | None`，`cancel_candidate() -> None`，`resume_after_dispense() -> bool`。
- `scored=False` 表示該影格沒有做 SFace 比對；單臉且 track 不變時維持候選，但不能增加有效比對次數。`scored=True, person_id=None` 表示這次比對是 Unknown，必須取消候選。

- [ ] **Step 1: Write failing tests** — 同一 track 與 `people.id` 兩次有效比對後再過 5 秒只發一次事件；無臉、多人、Unknown、track／person 變更取消重計；暫停時忽略後續影格；只有 `resume_after_dispense()` 重設等待狀態；拒絕無效時間與 ID。
- [ ] **Step 2: Run tests to verify RED** — `.venv/bin/python -m unittest discover -s tests -p test_recognition_handoff.py -v` 應因缺少模組或行為而失敗。
- [ ] **Step 3: Implement `RecognitionHandoffGate`** — 只持有候選 track、person、連續比對數、確認時間與等待狀態；不匯入相機、LCD、GPIO 或水泵。
- [ ] **Step 4: Run tests to verify GREEN** — 同 Step 2 命令，所有測試通過。

### Task 2: 接入 PIR CLI 與手動恢復

**Files:**
- Modify: `raspberry_pi/recognition/live_recognize.py`
- Modify: `tests/test_live_recognize.py`
- Modify: `raspberry_pi/recognition/README.md`

**Interfaces:**
- Consumes: Task 1 的 `RecognitionHandoffGate` 與 `RecognitionHandoff`。
- Extend: `main(..., handoff_sink: Callable[[RecognitionHandoff], None] | None = None) -> int`；完成時呼叫一次，未設定時仍輸出辨識完成訊息與 PID。
- Add: PIR 模式的 `SIGUSR1` handler；只在 `gate.waiting_for_dispense` 時接受恢復，離開時恢復原處理器。
- CLI: `--recognized-hold-seconds` 預設 `5`，僅搭配 `--pir-gpio`；保留 `--pir-hold-seconds 30` 用於尚未辨識成功的低電位逾時。

- [ ] **Step 1: Write failing tests** — 假 PIR 常高、假影格／時鐘與假 LCD 驗證辨識成功後 5 秒釋放相機並顯示等待；不識別或多人不鎖定；提前恢復被忽略；等待中手動恢復可再次開相機；回呼／釋放失敗清理；無 PIR 舊模式不受影響。
- [ ] **Step 2: Run focused tests to verify RED** — `.venv/bin/python -m unittest discover -s tests -p test_live_recognize.py -v` 至少新測試失敗。
- [ ] **Step 3: Integrate gate and signal** — 每一影格向 gate 傳入 face_count、track ID 與本影格是否有有效比對；完成後先送交接事件，再清除即時身分、釋放相機、重設追蹤器及 PIR timer；LCD 顯示 `Waiting for water stop`。等待中不開相機，手動恢復後重新依 PIR 判斷。
- [ ] **Step 4: Update README** — 說明辨識成功 5 秒、無有效辨識的 30 秒逾時、`kill -USR1 <PID>`、目前沒有出水控制，並註明 GPIO 電壓仍未量測。
- [ ] **Step 5: Run focused tests to verify GREEN** — `.venv/bin/python -m unittest discover -s tests -p test_recognition_handoff.py -v` 與 `test_live_recognize.py` 均通過。

### Task 3: 驗證並部署到 Pi

**Files:**
- Deploy: `live_recognize.py`、`recognition_handoff.py` 到 `/home/user/workspace/aiot-recognition/`，先備份 Pi 既有程式。

- [ ] **Step 1: Local verification** — `compileall`、CLI `--help`、`git diff --check`、相關測試；完整測試若受環境依賴阻擋，記錄精確錯誤。
- [ ] **Step 2: Pi read-only preflight** — 檢查無其他相機程序、Pi 溫度、既有程式備份與目標目錄；核對上傳檔案雜湊並執行 Pi 端語法與 `--help`。
- [ ] **Step 3: Short device test** — PIR 觸發後讓已註冊者入鏡，觀察 5 秒後相機資源釋放、LCD 等待、Pi CPU／溫度；送 `kill -USR1 <PID>` 後觀察再次辨識。若不能取得真實臉部結果，明確標為未驗證，不宣稱成功。
- [ ] **Step 4: Report** — 對照設計逐項報告軟體測試與真機觀察，說明目前仍無水泵控制及未量測的 OUT 電壓，不提交或推送。
