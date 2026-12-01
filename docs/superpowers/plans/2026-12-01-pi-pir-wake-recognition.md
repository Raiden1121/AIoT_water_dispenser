# Pi PIR Wake Recognition Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** PIR 人體感測器觸發後才開 Pi Cam 與 LCD 辨識，訊號結束 30 秒後釋放相機。

**Architecture:** 以既有 `live_recognize.py` 為唯一相機和 LCD 擁有者。獨立 PIR GPIO adapter 與純計時狀態邏輯供主迴圈使用；未啟用 PIR 時維持既有流程。

**Tech Stack:** Python 3、gpiozero／lgpio（Pi 5）、Picamera2、OpenCV、unittest。

**Spec:** `docs/superpowers/specs/2026-12-01-pi-pir-wake-recognition-design.md`

## Global Constraints

- PIR 是喚醒訊號；不授權出水，不改人臉資料庫或水泵控制。
- GPIO27 是 BCM 編號／實體 Pin 13；PIR 高電位視為觸發的初始假設，真機需量測確認。
- `--pir-gpio` 未指定時維持原有 Mac GUI、Pi headless 與 LCD 行為。
- 真機 GPIO 測試前須量到 OUT 對 GND 的最高電位不超過 3.3V；軟體測試不得碰實體 GPIO。
- 保留工作樹所有既有未提交的 LCD／辨識改動；依使用者偏好不執行 git add／commit／push。

## Review Focus

- PIR 啟動時已為高電位：應只開一台相機，不重複建立。
- PIR 高電位持續不降：相機保持開啟；溫度不會因待機機制自動下降。
- PIR 讀取丟例外或傳回未知狀態：關閉相機、清除身分觀測並非零退出。
- 相機開啟、讀影格或 LCD 寫入失敗：釋放已開資源且不保留上次姓名。
- 低電位逾時前重觸發：重設 30 秒計時，不閃斷相機。

---

### Task 1: PIR 訊號與待機狀態

**Files:**
- Create: `raspberry_pi/recognition/pir_wake.py`
- Create: `tests/test_pir_wake.py`

**Interfaces:**
- `PirInput(gpio: int)`：以 gpiozero 輸入 GPIO，`read_pir_motion() -> bool` 與 `close() -> None`；延遲匯入套件。
- `PirWakeTimer(hold_seconds: float)`：`update(motion: bool, now: float) -> bool` 回傳是否應保持相機開啟；高電位刷新最後觸發時間，低電位超過保持時間回傳 False。

- [ ] 寫失敗測試：首次低電位不開啟；首次高電位開啟；持續高電位保持；低電位 30 秒邊界關閉；重觸發延後關閉；無效參數拒絕；GPIO adapter 使用假 gpiozero 驗證 BCM 腳與清理。
- [ ] 執行 `python -m unittest discover -s tests -p test_pir_wake.py -v`，確認新測試因功能尚未存在而失敗。
- [ ] 實作 `PirInput`、`PirWakeTimer`，以短且可測的介面隔離硬體。
- [ ] 重跑相同測試，確認通過。

### Task 2: 既有辨識程序加入可選 PIR 模式

**Files:**
- Modify: `raspberry_pi/recognition/live_recognize.py`
- Modify: `tests/test_live_recognize.py`

**Interfaces:**
- 新 CLI：`--pir-gpio 27`（選用）與 `--pir-hold-seconds 30`（預設值）；僅啟用 PIR 時建立 `PirInput`。
- `main(..., observation_sink=...)` 維持原介面；把相機打開時間移到 PIR 觸發之後、逾時即釋放。

- [ ] 寫失敗測試：待機不呼叫 `open_camera`；高電位觸發只開一次；低電位逾時釋放；重新觸發重建相機和追蹤器；未知訊號、GPIO 例外、相機／LCD 例外清理；原有無 PIR 模式保持。
- [ ] 執行 `python -m unittest discover -s tests -p test_live_recognize.py -v`，確認新增測試先失敗。
- [ ] 最小修改主迴圈：PIR 只管相機生命週期，既有辨識／LCD 繪製不複製；在待機與故障時發送無效觀測，清空 LCD；所有出口在 `finally` 釋放相機、GPIO 與 LCD。
- [ ] 執行同組測試，再跑 `python -m unittest discover -s tests -v` 與 `python -m compileall -q raspberry_pi/recognition`。

### Task 3: 使用說明與真機邊界

**Files:**
- Modify: `raspberry_pi/recognition/README.md`

**Interfaces:**
- 記錄手動啟動命令、GPIO27／Pin 13、30 秒預設逾時、停止命令；標出 OUT 量測前只可做軟體測試。

- [ ] 補充 PIR 模式使用、待機狀態、錯誤退出、保持時間及實際 GPIO 安全前提。
- [ ] 執行 `git diff --check`、CLI `--help`，檢查選項與文件一致。
- [ ] 只在 OUT 最高電位與板上腳位實測後才上傳／執行真機 GPIO 模式；記錄待機、觸發、逾時、重觸發及溫度結果，不能以本機測試替代。
