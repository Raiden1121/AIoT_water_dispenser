# Pi 開機待機畫面設計

## 目的與現況

Pi 5 的 SPI LCD 開機後再次全白。2026-12-08 SSH 檢查確認 `/dev/fb0` 為 `fb_st7789v`、240×320、16 bpp；`aiot-recognition.service` 是 `disabled/inactive`，本次開機沒有服務日誌，也沒有程序使用 framebuffer。手動呼叫既有 `LcdDisplay.show_standby()` 成功寫入。使用者希望每次開機顯示既有待機圖。

## 方案

- **採用：獨立的單次開機待機服務。** 啟動後等待 framebuffer 就緒，呼叫既有 `LcdDisplay.show_standby()`，寫入後退出。這條路徑不讀 PIR、不開相機、不控制水泵；往後若啟用辨識服務，辨識程序仍可接手 LCD。
- 啟用既有辨識服務也會顯示待機圖，但目前 PIR OUT 最高電壓及無人時回低電位尚未確認，不適合此時開機執行。

## 行為與限制

1. 在 `raspberry_pi/recognition/` 新增小型啟動入口，只等待 `/dev/fb0` 及其 sysfs 幾何資訊最多 30 秒，之後沿用 `LcdDisplay` 的面板校驗、方向與顏色編碼。等待逾時或寫入失敗時以非零狀態結束並留下錯誤。
2. 新增 `Type=oneshot` 的 systemd 系統服務，以 `user` 身分在每次開機執行一次；啟用後不長駐。不得新增辨識、相機、GPIO 或水泵相依。未來兩個服務若同時在開機排程，待機寫入應先於辨識服務。
3. 本機測試就緒、延遲就緒與逾時路徑；Pi 上先驗證服務定義和手動啟動，再啟用、重開機、檢查 systemd 與 journal。實體畫面須由使用者確認。重新開機至 LCD 驅動建立前仍可能短暫顯示面板預設白色。
4. 保持 `aiot-recognition.service` 停用；不變更 PIR 接線與設定。部署只覆蓋本次新增入口及單次服務，不改私人人臉資料庫、模型或既有畫面素材。
