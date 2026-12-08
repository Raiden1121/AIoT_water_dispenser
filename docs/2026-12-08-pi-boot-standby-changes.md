# 2026-12-08 Pi 開機待機畫面修改紀錄

## 問題

本次 SSH 檢查確認 Pi 的 `/dev/fb0` 已由 `fb_st7789v` 建立，為 240×320、16 bpp。`aiot-recognition.service` 是 `disabled/inactive`，本次開機沒有該服務日誌，也沒有程序使用 framebuffer。手動呼叫既有 `LcdDisplay.show_standby()` 成功寫入。全白畫面的直接原因是開機後沒有程序寫入待機圖；實體畫面仍須由使用者確認。

## 變更

- `standby_on_boot.py` 在 framebuffer 與 sysfs 資訊就緒後呼叫原本的 `LcdDisplay.show_standby()`，最多等待 30 秒。讀取、色彩與方向處理仍在 `lcd_display.py`。
- `aiot-standby.service` 是每次開機執行一次的 systemd 服務，以 `user` 身分運作；若辨識服務未來也排入開機，待機服務先執行。
- 辨識服務維持停用，待機服務不接觸 PIR、相機或出水硬體。

## 驗證

本機 `tests.test_standby_on_boot` 與 `tests.test_lcd_display` 共 14 項通過；相關辨識測試在實作前的 46 項基線通過。`compileall` 與 `git diff --check` 通過。全套 `unittest discover` 執行 199 項，3 個 API 模組因環境缺少 `httpx2` 無法匯入，與本次 LCD 路徑無關。

兩個新增檔案上傳後的 SHA-256 與本機一致，Pi 上 `python3 -m py_compile` 與 `systemd-analyze verify` 通過。手動啟動 `aiot-standby.service` 時，journal 記錄待機圖寫入成功且 `ExecMainStatus=0`。服務已 `enabled`。重開機後，2026-12-08 14:02:45（台北時間）的本次開機 journal 再次記錄寫入成功；`Result=success`、`ExecMainStatus=0`。從 `/dev/fb0` 讀回 153,600 bytes，與既有待機 PNG 經原本方向及 RGB565 編碼後的資料完全一致。辨識服務仍為 `disabled/inactive`。

使用者在重開機後現場確認實體 LCD 顯示水滴待機圖，畫面正常。待機服務是 `Type=oneshot`，寫入後顯示 `inactive (dead)` 屬正常結果。Linux 建立 framebuffer 之前仍可能短暫看到面板預設白色；本次不量測開機初期的精確白屏時間，也不宣稱 PIR 電氣條件已驗收。
