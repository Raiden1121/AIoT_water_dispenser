# Pi LCD Standby Screen Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** PIR 待機時在 Pi 的 240×320 SPI LCD 顯示白底水滴品牌畫面，其他辨識狀態維持現行行為。

**Architecture:** 專案內存一張 240×320 靜態 PNG。`LcdDisplay` 讀取並沿用已實測的 RGB565／180° framebuffer 路徑；`live_recognize.py` 只把 PIR 待機的三個畫面切換點改為新方法。

**Tech Stack:** Python 3、OpenCV、NumPy、SVG 與 `rsvg-convert`（只用於產生圖檔）、unittest、Pi `fb_st7789v` framebuffer。

**Spec:** `docs/superpowers/specs/2026-12-01-pi-lcd-standby-screen-design.md`

## Global Constraints

- 只在 PIR 待機顯示新畫面；相機辨識、`Waiting for water stop`、錯誤與停止畫面不變。
- LCD 240×320、16 bpp，沿用 `encode_st7789v_rgb565` 和實體畫面所需的 180° framebuffer 旋轉。
- 沒有 `--pir-gpio` 的 Mac GUI、Pi headless 及 LCD 持續辨識不改。
- 專案已有未提交的 LCD／PIR／辨識修改；保留它們，不提交或推送。
- 真機上 GPIO27 閒置時曾持續高電位；短時間測試後停止程序，不宣稱 PIR 待機常駐已驗收。

## Review Focus

- 圖檔遺失或尺寸錯誤時不得留下已開啟的 GPIO／LCD／相機；Task 2 測試。
- 待機圖必須經同一個色彩與方向轉換，實體 LCD 不應反色或倒立；Task 2 測試與 Pi 目視。
- PIR 低電位 30 秒關閉相機後應顯示待機圖；Task 3 測試。
- `SIGUSR1` 恢復且 PIR 常高時應立即進入相機，不把待機圖留在畫面上；Task 3 測試。
- 非 PIR 模式不能依賴靜態圖或新增畫面切換；Task 3 既有測試。

---

### Task 1: 240×320 靜態待機圖

**Files:**
- Create: `raspberry_pi/recognition/assets/standby_240x320.png`
- Create: `raspberry_pi/recognition/assets/standby_240x320.svg`（可編輯來源；執行時不讀取）
- Test: `tests/test_lcd_display.py`

- [ ] **Step 1: Write failing asset test** — 驗證 PNG 存在、由 OpenCV 解碼為 `(320, 240, 3)`，四角為白色，中央圖案與下方文字區有非白像素。
- [ ] **Step 2: Verify RED** — `.venv/bin/python -m unittest discover -s tests -p test_lcd_display.py -v` 應因圖檔缺失失敗。
- [ ] **Step 3: Create asset** — 依使用者參考圖繪製藍色水滴、`小水滴`、`AIoT Smart Dispenser`、`STANDBY / 待機中`；保存 SVG 與預先渲染的 PNG。圖片保持白底與可讀留白。
- [ ] **Step 4: Verify GREEN and inspect image** — 同一測試通過，使用影像檢視工具檢查實際 240×320 構圖。

### Task 2: LCD 待機畫面入口

**Files:**
- Modify: `raspberry_pi/recognition/lcd_display.py`
- Test: `tests/test_lcd_display.py`

**Interfaces:**
- Produce: `LcdDisplay.show_standby() -> None`。
- Consume: Task 1 的靜態 PNG，路徑相對 `lcd_display.py`；沿用 `encode_st7789v_rgb565`。

- [ ] **Step 1: Write failing tests** — 假 framebuffer 中 `show_standby()` 寫入恰好 `240*320*2` bytes，白角與 Logo 像素經現有方向／色彩處理；缺檔或錯尺寸應明確報錯並可清理。
- [ ] **Step 2: Verify RED** — `.venv/bin/python -m unittest discover -s tests -p test_lcd_display.py -v` 至少新測試失敗。
- [ ] **Step 3: Implement** — `LcdDisplay` 初始化時載入並驗證 PNG，預先轉成 framebuffer bytes；`show_standby()` 寫入一次並檢查完整寫入。非 PIR LCD 模式可載入資產，但不改原畫面。
- [ ] **Step 4: Verify GREEN** — LCD 測試全過。

### Task 3: PIR 待機切換與操作說明

**Files:**
- Modify: `raspberry_pi/recognition/live_recognize.py`
- Modify: `raspberry_pi/recognition/README.md`
- Test: `tests/test_live_recognize.py`

**Interfaces:**
- Consume: Task 2 的 `LcdDisplay.show_standby() -> None`。

- [ ] **Step 1: Write failing transition tests** — 啟動待機、PIR 低電位逾時、`SIGUSR1` 恢復後的等待呼叫 `show_standby()`；相機辨識與 `Waiting for water stop` 仍原樣；非 PIR 模式不呼叫它。
- [ ] **Step 2: Verify RED** — `.venv/bin/python -m unittest discover -s tests -p test_live_recognize.py -v` 至少新測試失敗。
- [ ] **Step 3: Replace three standby call sites** — 只替換 `Waiting for motion` 的 LCD 呼叫；更新 README 的圖檔部署清單與顯示說明。
- [ ] **Step 4: Verify GREEN** — LCD、PIR、辨識相關測試通過；`compileall`、CLI `--help`、`git diff --check` 通過。

### Task 4: Pi 部署與短時間目視確認

**Files:**
- Deploy: `lcd_display.py`、`live_recognize.py`、`assets/standby_240x320.png` 至 `/home/user/workspace/aiot-recognition/`。

- [ ] **Step 1: Preflight** — 確認 Pi 無其他辨識／預覽程序，備份目標檔案，量測目前溫度與 GPIO27 高低。
- [ ] **Step 2: Upload and verify** — 上傳三檔，檢查 SHA256、Pi 端語法及 PNG 240×320。
- [ ] **Step 3: Bounded visual test** — 先單獨顯示待機圖供使用者確認方向、顏色、排版，再短時間執行 PIR 模式觀察畫面切換；如 GPIO27 持續高電位，不留下背景辨識程序。
- [ ] **Step 4: Report** — 說明本機測試與真機觀察的界線、圖像外觀及剩餘 PIR／電壓限制。
