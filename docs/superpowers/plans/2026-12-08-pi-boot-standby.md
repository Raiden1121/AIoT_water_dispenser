# Pi Boot Standby Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 每次 Pi 開機在 LCD framebuffer 就緒後自動寫入既有待機圖。

**Architecture:** `standby_on_boot.py` 只負責等待裝置及呼叫 `LcdDisplay.show_standby()`；畫面讀取、幾何校驗、方向與 RGB565 編碼仍由原模組負責。`aiot-standby.service` 單次執行這個入口，與辨識服務分離。

**Tech Stack:** Python 3、OpenCV、fb_st7789v、systemd。

**Spec:** `docs/superpowers/specs/2026-12-08-pi-boot-standby-design.md`

## Global Constraints

- 只等待 `/dev/fb0` 與 sysfs 資訊，最多 30 秒；錯誤須記錄於 journal。
- 不讀 PIR、不開相機、不控制水泵；`aiot-recognition.service` 維持停用。
- 不變更 `lcd_display.py`、待機 PNG、私人人臉資料庫或模型。
- 不做 `git add`、commit、push；改動留在目前工作目錄。

## Review Focus

- framebuffer 晚於服務啟動：在期限內出現後仍應成功寫入。
- framebuffer 永遠缺席：期限到應退出失敗，不能無限等待。
- sysfs 存在但規格不符：沿用 `LcdDisplay` 的明確錯誤，不應把錯誤當成等待。
- 待機圖不存在或損壞：沿用 `LcdDisplay` 的錯誤，不應回報成功。
- 未來辨識服務同時排程：待機單次寫入須先完成，讓辨識程序接手後不被覆蓋。

---

### Task 1: 開機待機入口

**Files:**
- Create: `raspberry_pi/recognition/standby_on_boot.py`
- Test: `tests/test_standby_on_boot.py`

**Interfaces:** `show_standby_when_ready(fb_path: str | Path = "/dev/fb0", sysfs_path: str | Path = "/sys/class/graphics/fb0", timeout_seconds: float = 30.0, poll_seconds: float = 0.1) -> None`；CLI `main() -> int`。

- [x] 測試已就緒裝置寫入整張待機圖、延遲出現仍寫入、逾時拋出 `TimeoutError`、規格錯誤與 CLI 失敗退出；既有 `tests.test_lcd_display` 覆蓋缺圖錯誤。執行 `.venv/bin/python -m unittest tests.test_standby_on_boot -v` 確認先因缺少模組而失敗。
- [x] 實作等待與單次寫入，不複製 LCD 編碼；CLI 失敗回傳非零並輸出錯誤。
- [x] 重跑新測試與 `tests.test_lcd_display`，14 項通過。

### Task 2: systemd 服務與本機檢查

**Files:**
- Create: `raspberry_pi/recognition/systemd/aiot-standby.service`
- Modify: `raspberry_pi/recognition/README.md`

**Interfaces:** `Type=oneshot`、`User=user`、`WorkingDirectory=/home/user/workspace/aiot-recognition`，`ExecStart=/usr/bin/python3 -u /home/user/workspace/aiot-recognition/standby_on_boot.py`，`WantedBy=multi-user.target`，`Before=aiot-recognition.service`。

- [x] 撰寫 unit 與操作說明；確認無 PIR、相機或水泵命令。
- [x] 執行聚焦測試、語法檢查及 `git diff --check`。

### Task 3: Pi 部署與開機驗證

**Files:**
- Deploy: `standby_on_boot.py`、`aiot-standby.service`
- Modify: `docs/2026-12-08-pi-boot-standby-changes.md`

- [x] 安裝新增入口及 unit；SHA-256 與本機一致，`systemd-analyze verify` 通過；手動啟動 journal 記錄寫入成功與退出碼 0。
- [x] 啟用待機 unit，重開機後核對 `is-enabled`、journal、framebuffer 與辨識服務仍停用。`/dev/fb0` 的 153,600 bytes 與待機圖預期資料完全一致。
- [x] 使用者現場確認重開機後實體 LCD 顯示水滴待機圖，畫面正常。
- [x] 記錄實際結果與未驗證邊界，回報工作目錄狀態。

2026-12-08 全套 `unittest discover` 執行 199 項，3 個 API 模組因環境缺少 `httpx2` 無法匯入；與本次 LCD 變更無關。`aiot-standby.service` 為 `Type=oneshot`，成功後顯示 `inactive (dead)` 是預期狀態，應以 `Result=success`、`ExecMainStatus=0` 與本次開機 journal 判斷。
