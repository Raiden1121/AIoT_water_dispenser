# Pi 5 USB Cam、PIR 與 SPI LCD 辨識展示設計

## 現況與目標

2026-12-07 以 SSH 檢查 `rpi-final.local`：沒有 `live_recognize.py` 或其他 LCD 預覽程序；`/dev/fb0` 為 `fb_st7789v`、240×320、16 bpp，SPI framebuffer 已載入。向 framebuffer 寫入符合此面板反相設定的純色後，使用者確認 LCD 由全白變黑；再用既有 `LcdDisplay.show_standby()` 顯示白底水滴待機圖，使用者確認畫面完整、右下角小白塊消失。故本次白屏由「沒有程式持續寫畫面」解釋，不能由白屏推論 LCD 接線損壞。

Pi 的 UVC USB Cam 枚舉為 `/dev/video0`（`/dev/video1` 為同一裝置的第二節點），且有穩定別名 `/dev/v4l/by-id/usb-Generic_USB2.0_PC_CAMERA-video-index0`；OpenCV `VideoCapture(0, CAP_V4L2)` 已開啟並讀得 640×480 BGR 影格。現有 `live_recognize.py` 只允許 `--lcd --camera-backend picamera2`，且凡 LCD 模式都套用 Pi Cam 專用方向轉換。目標是在**同一支辨識程式**支援 USB Cam + LCD，沿用 PIR GPIO27 喚醒、已註冊人臉／Unknown、成功後五秒交接與 `SIGUSR1` 模擬出水結束；並依使用者選擇，Pi 開機後自動啟動待機與辨識服務。不接水泵、不儲存影像、不改身分判斷與資料庫。

## 方案與取捨

- **擴充現有 `CameraSource` 與 LCD 路徑（建議）**：OpenCV 已能讀 USB Cam，LCD 輸出和 PIR 狀態機也已有共用介面。只需解開 CLI 限制、把影格方向處理依 backend 分流，並驗證實機顯示。可保留既有 Pi Cam／Mac 行為。
- **另寫 USB Cam 預覽程序**：起初較快，但會複製人臉辨識、PIR 和交接狀態，與原程式結果容易分歧，不採用。
- **改用 Picamera2 讀 USB Cam**：目前 USB Cam 已在 V4L2/OpenCV 路徑可用，換擷取堆疊不會改善這個 CLI 限制，不採用。

## 行為設計

1. `--camera-backend opencv --camera 0 --lcd` 在 Pi 上可用；另外增加可選的 `--camera-device` 以接受 `/dev/v4l/by-id/...-video-index0`，供開機服務穩定指向這台 USB Cam。`--camera-device` 僅供 OpenCV backend 使用，與 `--camera` index 擇一；既有未指定路徑的行為不變。`--lcd` 仍與 `--headless` 互斥，仍須通過 `LcdDisplay` 對 framebuffer 名稱、大小與色深的檢查。
2. Pi Cam 保留已實測的 `orient_pi_frame()`。USB Cam 先以原生 BGR 影格作辨識與顯示，不套用 Pi Cam 方向修正；若現場方向不正，提供明確的 USB 畫面旋轉（0／90／180／270 度）與水平鏡像選項，轉換在 YuNet 偵測之前一次完成，使畫面、人臉框和姓名共用同一座標。LCD 的既有 RGB565 反相、紅藍補償及面板 180° 校正不改。
3. PIR 閒置顯示既有水滴待機圖、相機釋放；觸發後開啟 USB Cam，顯示即時辨識；同一位已註冊者穩定辨識五秒後釋放相機並顯示 `Waiting for water stop`；收到 `SIGUSR1` 才回到待機。無臉、Unknown、多人與讀影格失敗不得假定已辨識成功。
4. 停止時釋放 UVC 相機、LCD 與 PIR。若 USB Cam 不存在或讀影格失敗，顯示現有 `Camera error` 並留下可讀錯誤，不沿用上一位姓名。
5. 新增單一 systemd 系統服務 `aiot-recognition.service`，以 `user` 身分在 Pi 開機後執行既有辨識程式的 OpenCV + LCD + PIR 模式。服務使用固定 USB 裝置別名、現有 640×480、GPIO27、30 秒 PIR 保持和 5 秒辨識保持參數；以 `Restart=on-failure` 與短暫重試間隔處理程式錯誤，並透過 journal 查看錯誤。正常停止時不自動重啟。開機時先顯示既有待機圖，相機保持關閉，直到 PIR 觸發；仍處於 `Waiting for water stop` 時，系統服務的主 PID 接收 `SIGUSR1` 模擬出水結束。保留 `systemctl stop/start/status` 的手動控制，避免同時啟動第二份辨識程序。

## 實作與驗證流程

1. 在 `tests/test_live_recognize.py` 加入 CLI 接受 OpenCV+LCD、USB 方向／框座標、PIR 喚醒到五秒交接、相機錯誤釋放資源的聚焦測試；保留原有 Pi Cam 方向與 LCD 測試。
2. 在 `raspberry_pi/recognition/live_recognize.py` 內沿用 `CameraSource`，讓 LCD 和相機 backend 可組合；方向處理按 backend 與明確選項決定，避免複製辨識主迴圈。只在需要時擴充 `lcd_display.py` 的純影格轉換函式。
3. 執行聚焦測試、Python 語法檢查與 `git diff --check`；將改動的程式及必要文件部署到 Pi，保留 Pi 上私有人臉資料庫與模型。服務定義放在版本庫中，Pi 以單一 systemd unit 載入，不複製辨識主迴圈。
4. Pi 真機先在前景手動測 USB Cam + LCD 即時畫面，再測 PIR 待機→喚醒→辨識五秒→等待出水→`SIGUSR1` 恢復。由使用者確認畫面方向、色彩、框／姓名位置、更新與停止後釋放相機；方向不符則只調整 USB 專屬選項。確認後啟用服務，檢查 `systemctl status`／journal，再重開機驗證待機圖自動出現、PIR 喚醒和相機釋放。
5. 更新 Pi 操作文件：服務啟停、查看日誌、取得主 PID、送 `SIGUSR1`、USB Cam 缺席時的錯誤處理，以及 Pi Cam 手動展示指令。記錄真機實測與尚待確認的 PIR 電氣條件。

## 開機行為與硬體邊界

目前辨識程式沒有開機自啟；單獨寫入待機圖會在 LCD 上保持到下一次寫入，但重開機後若無程序執行仍可能是全白。Pi 上查無現有辨識／LCD systemd 服務，故新增服務不需取代既有 unit。使用者已選擇開機自動啟動。啟用無人值守服務前，仍須量測 PIR OUT 對 Pi GND 的最高電位（含剛上電與觸發時）不超過 3.3V，並確認無人時 GPIO27 能回到低電位；2026-12-01 曾觀察到 GPIO27 持續高電位。若這兩項尚未確認，先完成程式、部署與手動驗證，但不把長時間自啟視為已驗收；避免高電位時相機一直開啟。這次不接流量計或繼電器，也不啟動水泵。
