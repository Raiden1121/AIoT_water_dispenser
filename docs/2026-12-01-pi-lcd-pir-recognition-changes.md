# 2026-12-01 Pi LCD、PIR 與人臉辨識修改紀錄

## 本次完成的流程

沿用 `raspberry_pi/recognition/live_recognize.py` 作為唯一的相機與辨識程序，不另開一套辨識服務。現在可手動啟動 PIR 模式：

`PIR 待機 → 偵測移動後開啟 Pi Cam → LCD 顯示即時影像、人臉框與姓名／Unknown → 同一位已註冊者穩定辨識 5 秒 → 關閉相機並等待出水結束 → 手動送出恢復訊號 → 回到 PIR 待機`

這是辨識展示流程。沒有接上出水控制、水流量感測器或水泵；`kill -USR1` 目前只模擬「出水結束」，不會操作水泵。

## 主要修改與做法

| 檔案 | 修改內容 |
| :--- | :--- |
| `raspberry_pi/recognition/lcd_display.py` | 新增 240×320、16 bpp framebuffer 輸出，檢查驅動為 `fb_st7789v`；將影像縮放、畫人臉框及文字，再依實測結果校正畫面方向與 RGB565 顏色。`fb_st7789v` 是目前使用的驅動名稱，LCD 實際控制晶片型號尚未由硬體讀出。 |
| `raspberry_pi/recognition/pir_wake.py` | 用 `gpiozero` 讀取 BCM GPIO27 的高電位觸發訊號；PIR 回到低電位後，仍保持相機運作 30 秒再關閉。 |
| `raspberry_pi/recognition/recognition_handoff.py` | 將辨識交接條件獨立成狀態邏輯：同一個臉部追蹤與同一個 `people.id` 需有兩次有效 SFace 比對，之後再保持 5 秒。無臉、多人、Unknown、換人或相機讀取失敗會取消計時。完成後只發出身分交接事件，不代表已獲准出水。 |
| `raspberry_pi/recognition/live_recognize.py` | 在原有 YuNet／SFace 與 Picamera2 流程加入 `--lcd`、`--pir-gpio`、`--pir-hold-seconds`、`--recognized-hold-seconds`。PIR 待機時不開相機；交接後釋放相機、清除即時身分與追蹤狀態，LCD 顯示 `Waiting for water stop`。只在此等待狀態接受 `SIGUSR1`，收到後重新依 PIR 訊號判斷是否開相機。未啟用 PIR 時保留原本持續辨識行為。 |
| `raspberry_pi/recognition/README.md` | 補上 Pi 操作、PIR 接線與未驗證的電氣條件。 |
| `tests/test_lcd_display.py`、`tests/test_pir_wake.py`、`tests/test_recognition_handoff.py`、`tests/test_live_recognize.py` | 加入畫面編碼、PIR 開關、五秒交接、恢復訊號與資源清理的測試。 |

程式審查後又修正兩個時序問題：相機短暫讀取失敗時會重算辨識保持時間；恢復期間再次收到 `SIGUSR1` 不會讓下一輪交接自動解除等待。

## Pi 上的使用方式

工作目錄為 `/home/user/workspace/aiot-recognition`。確認沒有其他程序占用相機後，可在 Pi 的 SSH 終端執行：

```bash
cd ~/workspace/aiot-recognition
nohup python3 -u live_recognize.py \
  --camera-backend picamera2 --camera 0 --lcd \
  --width 640 --height 480 \
  --pir-gpio 27 --pir-hold-seconds 30 --recognized-hold-seconds 5 \
  > /tmp/pir_recognition.log 2>&1 < /dev/null &
echo $! > /tmp/pir_recognition.pid
```

```bash
# 查看執行狀態與紀錄
ps -p "$(cat /tmp/pir_recognition.pid)" -o pid,etime,cmd
tail -f /tmp/pir_recognition.log

# LCD 顯示 Waiting for water stop 後，模擬出水結束
kill -USR1 "$(cat /tmp/pir_recognition.pid)"

# 停止程序並釋放相機
kill -INT "$(cat /tmp/pir_recognition.pid)"
```

背景模式可在 SSH 登出後繼續執行，但**目前沒有開機自啟**；Pi 重開機後須重新啟動。`/tmp` 的 PID 檔不能作為重開機後程序仍在執行的證據，重新啟動時會再寫入新 PID。

## 已驗證與目前限制

- Pi 真機上，使用者確認即時畫面、方向、顏色、人臉框與姓名正常；LCD 仍有少量可接受的水平撕裂。
- 已註冊者入鏡後，使用者確認約 5 秒切到等待畫面。送出 `SIGUSR1` 後相機重新開啟，第二輪辨識也成功。審查後的最後修正版另完成 12 秒 Pi 啟動測試與語法檢查，但**沒有重新做完整的真實人臉交接測試**。
- 相關辨識測試 28 項通過，`compileall`、CLI `--help` 和 `git diff --check` 通過。完整測試共執行 185 項，其中 3 個 API 測試模組因本機虛擬環境缺少 `httpx2` 而無法匯入；不能宣稱整套測試通過。
- PIR 在沒有有效辨識時，GPIO27 仍持續讀到高電位，讓相機一直運作。背景試跑曾使 Pi 溫度升到 59.3°C，因此已停止程序；目前 Pi 上有程式檔，但**辨識程序沒有持續執行**。需查明 PIR 持續高電位的原因後，才適合無人值守使用。
- 使用者回報的 PIR 接線為 VCC→Pi 實體 Pin 2、OUT→Pin 13／GPIO27、GND→Pin 14。**OUT 對 GND 的電壓尚未量測**；GPIO 的數位高低讀值不能證明它不超過 Pi 可接受的 3.3V。接線與電氣相容性仍待確認。
- 人臉資料庫仍唯讀使用；沒有儲存即時影像，沒有接上水泵、YF-S401 水流量感測器或真正的「出水已結束」事件。

## 後續新增：PIR 待機畫面

PIR 模式尚未偵測到人時，LCD 現在顯示白底的「小水滴」水滴 Logo、`AIoT Smart Dispenser` 與 `STANDBY / 待機中`。圖案以可編輯的 `raspberry_pi/recognition/assets/standby_240x320.svg` 保存，預先轉成 240×320 PNG；Pi 執行時只讀 PNG，無須安裝中文字型。`LcdDisplay.show_standby()` 沿用原有 180° 方向校正和 RGB565 輸出。`live_recognize.py` 僅在 PIR 初始待機、PIR 低電位逾時關閉相機、手動恢復後重新待機這三處切換到新畫面。辨識影像與「Waiting for water stop」畫面維持原流程。

本機 LCD 與辨識相關測試共 29 項通過；Pi 端語法、圖檔尺寸與上傳檔案雜湊檢查通過。使用者在實體 LCD 確認待機圖方向、顏色、裁切正常，也確認短時間整合測試能從待機切換到相機辨識，再於辨識成功後顯示「Waiting for water stop」。測試程序已停止，沒有留下相機背景程序。完整測試仍有 3 個 API 測試模組因本機缺少 `httpx2` 無法匯入；PIR OUT 電壓尚未量測，且 GPIO27 閒置時曾持續為高電位，無人值守前仍須處理。

## 相關設計與操作文件

- [Pi Cam 與 LCD 設計](superpowers/specs/2026-12-01-pi-face-recognition-lcd-design.md)
- [PIR 喚醒設計](superpowers/specs/2026-12-01-pi-pir-wake-recognition-design.md)
- [辨識交接設計](superpowers/specs/2026-12-01-pi-pir-recognition-handoff-design.md)
- [辨識工具操作說明](../raspberry_pi/recognition/README.md)
