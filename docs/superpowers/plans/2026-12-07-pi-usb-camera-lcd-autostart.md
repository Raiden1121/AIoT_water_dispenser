# Pi USB Cam、PIR 與 LCD 開機自啟實作計畫

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 讓 Pi 5 開機顯示既有 LCD 待機圖，PIR 觸發才以 USB Cam 執行人臉辨識，成功後五秒釋放相機並等待出水結束訊號。

**Architecture:** 擴充 `live_recognize.py` 的既有 `CameraSource` 選擇與影格方向處理，不複製辨識主迴圈。以一個 systemd service 執行同一支程式，LCD、PIR、交接狀態機及資料庫仍由原模組負責。

**Tech Stack:** Python 3、OpenCV/V4L2、YuNet/SFace、gpiozero、fb_st7789v、systemd。

**Spec:** `docs/superpowers/specs/2026-12-07-pi-usb-camera-lcd-design.md`

## 全域限制

- 保留 Pi Cam 原有方向修正及 Mac GUI／headless 行為；USB 方向轉換在 YuNet 之前執行一次。
- 不更動私人人臉資料庫、模型、LCD 反相／顏色補償、GPIO27、PIR 30 秒與辨識 5 秒參數。
- 不接流量計、繼電器或水泵；`SIGUSR1` 只模擬出水結束。
- 不 `git add`、commit 或 push；本機改動留在 worktree。
- 啟用長時間開機服務前，實測 PIR OUT 對 Pi GND 的最高電壓 ≤3.3V，無人時 GPIO27 可回低電位。

## 檢查重點

- USB 裝置不存在時，輸出相機錯誤、釋放資源，服務不應無限快速重啟。
- USB 方向調整後，人臉框與姓名須與螢幕影像同座標、同方向。
- `Unknown`、多人、無臉或斷續讀影格不交接已註冊身分。
- `Waiting for water stop` 時 PIR 即使維持高電位也不能重新開相機；僅主程序收到 `SIGUSR1` 可恢復。
- 系統重開機後只留一份服務；停止服務須釋放相機，並可手動啟動做診斷。

---

### Task 1: OpenCV USB 裝置路徑與 LCD 組合

**Files:** 修改 `raspberry_pi/recognition/live_recognize.py`、`tests/test_live_recognize.py`。

**Interfaces:** CLI 增加 `--camera-device PATH`，與明確指定的 `--camera INDEX` 互斥；`open_camera(camera_index: int | str, width: int, height: int, camera_backend: str = "opencv")` 在 Linux 路徑模式使用 `cv2.CAP_V4L2`，未指定時沿用原 index 模式。

- [x] 加入 CLI 測試：`--lcd --camera-backend opencv` 合法、OpenCV 路徑合法、路徑與 Picamera2／明確 index 組合被拒、`--lcd --headless` 仍被拒。執行 `.venv/bin/python -m unittest tests.test_live_recognize -v`，確認新增案例先失敗。
- [x] 實作參數與 `open_camera` 裝置選擇；保持原函式預設和現有測試 mock 可用。再次執行聚焦測試至通過。

### Task 2: USB 畫面方向與同座標辨識

**Files:** 修改 `raspberry_pi/recognition/live_recognize.py`、`tests/test_live_recognize.py`；只有轉換邏輯確實需要獨立時才修改 `lcd_display.py`。

**Interfaces:** 增加 `--usb-rotate {0,90,180,270}`、`--usb-mirror`；新增純函式 `orient_frame(frame_bgr: np.ndarray, camera_backend: str, usb_rotate: int = 0, usb_mirror: bool = False) -> np.ndarray`，Pi Cam LCD 路徑沿用 `orient_pi_frame()`，OpenCV 路徑依 USB 選項轉換。

- [x] 加入單元測試：帶不對稱標記的影格在 USB 預設、旋轉、鏡像與 Pi Cam LCD 模式得到預期像素；`FakeDetector.detect()` 所見影格與 `FakeLcd.show()` 所見影格一致，方框座標在同一影格上。確認新增案例先失敗。
- [x] 只在現有主迴圈的偵測前轉換影格，維持 LCD 末端 180° 面板校正。執行 `.venv/bin/python -m unittest tests.test_live_recognize tests.test_lcd_display -v`。

### Task 3: 失敗狀態與開機服務

**Files:** 修改 `raspberry_pi/recognition/live_recognize.py`、`tests/test_live_recognize.py`；新增 `raspberry_pi/recognition/systemd/aiot-recognition.service`。

**Interfaces:** `main()` 在 LCD／PIR／相機意外失敗時回傳非零值；正常 Ctrl+C 可正常退出。systemd 以 `User=user`、`WorkingDirectory=/home/user/workspace/aiot-recognition`、`ExecStart=/usr/bin/python3 -u ... --camera-backend opencv --camera-device /dev/v4l/by-id/usb-Generic_USB2.0_PC_CAMERA-video-index0 --lcd --pir-gpio 27 --pir-hold-seconds 30 --recognized-hold-seconds 5 --width 640 --height 480` 啟動；`Restart=on-failure`，設短暫重試與啟動頻率限制。

- [x] 加入測試：相機讀取錯誤使 `main()` 非零並釋放相機／PIR／LCD，待機狀態不開相機，辨識成功後仍可送 `SIGUSR1` 恢復。確認新增案例先失敗。
- [x] 修正泛用例外路徑的退出碼；新增 service unit，不更改辨識狀態機。執行聚焦測試、`.venv/bin/python -m compileall -q raspberry_pi/recognition`、`git diff --check`。

### Task 4: Pi 部署、實機驗證與操作文件

**Files:** 修改 `raspberry_pi/recognition/README.md`、`docs/2026-12-01-pi-lcd-pir-recognition-changes.md` 或新增本次變更紀錄；部署上述程式與 unit 至 Pi。

- [x] 比較 Pi 與本機目標檔案，備份 Pi 上會覆蓋的版本；只傳程式、靜態資產及服務檔，不複製私人 DB／模型。
- [ ] Pi 前景手動驗證：開機圖、USB 即時畫面、方向與框、PIR 停相機、五秒交接、`SIGUSR1` 恢復；依使用者實體觀察決定 USB 專屬方向選項。
- [ ] 量測 PIR OUT 最高電壓並確認無人時回低電位；未通過時保留部署但不啟用無人值守服務，明確記錄剩餘硬體條件。
- [ ] 安裝並啟用單一 systemd 服務；檢查 `systemctl status aiot-recognition` 與 journal、重開機後待機畫面、PIR 喚醒與相機釋放。更新操作文件含啟停、日誌、發 `SIGUSR1` 指令與測試結果。

2026-12-08 進度：USB Cam 與 LCD 的即時畫面、左右方向、完整視野及人臉框已於 Pi 實測；服務檔已安裝，`systemd-analyze verify` 通過，目前保持 `disabled`／`inactive`。PIR OUT 實際電壓與無人時回低電位尚未確認，使用者目前沒有三用電表。因此上面三項硬體與開機驗收核取方塊仍未完成；請勿將單次 GPIO 高低讀值當作電壓量測。
