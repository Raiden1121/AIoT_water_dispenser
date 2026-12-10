# 人臉辨識工具

本目錄目前有一套**本機 YuNet + SFace 測試工具**：照片註冊、單張照片辨識，以及使用攝影機的即時辨識。模型在本機 CPU 執行，不呼叫雲端服務。即時程式不會儲存相機照片或影片，也不會控制水泵；在選用 PIR／流量模式時會讀取對應 GPIO。一般取水模式可將完成的 mL 紀錄排入本機佇列，再送至後端 API。

這套工具使用 `data/faces_sface.sqlite3` 的現有資料格式；即時程式以唯讀模式載入 `people` 和 `face_embeddings`，不建立或改寫資料庫。資料庫和 `photos/` 含有私人臉部資料，請留在本機，不要提交到公開版本庫。

## Mac 即時辨識

從專案根目錄啟動虛擬環境，再執行：

```bash
cd ~/Desktop/AIoT_water_dispenser
source .venv/bin/activate
cd raspberry_pi/recognition
python live_recognize.py --camera 0
```

指定辨識門檻與攝影機解析度：

```bash
python live_recognize.py \
  --camera 0 \
  --threshold 0.50 \
  --detect-threshold 0.80 \
  --width 640 \
  --height 480
```

- `--threshold` 是 SFace cosine 相似度門檻，預設 `0.50`，沿用 `recognize_photo.py`。若最高分低於門檻，或最高兩名分數差小於 `0.05`，畫面顯示 `Unknown`。相似度不是正確率百分比，請用已註冊和未註冊的人實測調整。
- `--detect-threshold` 是 YuNet 人臉偵測門檻，與身分辨識門檻分開，預設 `0.80`。
- 畫面每影格更新；預設每 3 個影格執行一次特徵比對，並以該人臉最近 5 次結果中的至少 2 次確認身分。不同臉框有各自的短期結果記錄。
- 已辨識使用者顯示綠框，`Unknown` 顯示紅框。按 `Q` 或 `ESC` 結束。

程式以腳本所在目錄定位模型與資料庫，因此也可以從專案根目錄執行：

```bash
python raspberry_pi/recognition/live_recognize.py --camera 0
```

### macOS 攝影機權限

若程式顯示無法開啟攝影機，請至「系統設定 → 隱私權與安全性 → 相機」，允許你使用的 Terminal、IDE 或 Python 執行器存取相機，然後重新啟動程式。也請確認沒有其他程式占用相機；Mac 預設使用 `CAP_AVFOUNDATION`。

### 照片工具

- `enroll_photos.py`：為單一使用者註冊照片；重複註冊相同名稱會替換該使用者的特徵。
- `recognize_photo.py`：使用一張照片測試辨識結果。
- [Mac 照片註冊與辨識說明](README_photo_mac.md)：照片格式、註冊和單張照片測試流程。

## Raspberry Pi 5 即時辨識

將下列檔案放到 Pi 的同一個 `raspberry_pi/recognition/` 目錄結構：

- `live_recognize.py`、`lcd_display.py`、`pir_wake.py`、`recognition_handoff.py`、`flow_measurement.py`、`flow_idle.py`、`flow_pulse.py`、`water_reporter.py`、`measure_flow_pulses.py`、`face_photo_utils.py`、`face_store.py`、`identity.py`
- `assets/standby_240x320.png`（PIR＋LCD 模式的白底待機畫面；`assets/standby_240x320.svg` 是可編輯來源，Pi 執行時不讀取）
- `assets/flow_240x320.png`（裝水量畫面；SVG 為可編輯來源）
- `models/face_detection_yunet_2023mar.onnx`
- `models/face_recognition_sface_2021dec.onnx`
- 私人資料庫 `data/faces_sface.sqlite3`

在 Pi 上安裝支援 `cv2.FaceDetectorYN` 與 `cv2.FaceRecognizerSF` 的 OpenCV 版本。USB Camera 可使用 OpenCV backend；CSI 排線相機使用系統 Python 已安裝的 Picamera2：

```bash
python3 live_recognize.py \
  --camera-backend picamera2 \
  --camera 0 \
  --width 640 \
  --height 480 \
  --headless
```

- `--camera-backend picamera2` 使用 CSI 相機的 libcamera 擷取；`--camera` 是 Picamera2 相機 index。`--headless` 不開 Qt／OpenCV 視窗，辨識狀態變化會輸出到終端，適用 SSH 或未登入桌面的環境。
- USB Camera 可省略 `--camera-backend`，沿用 OpenCV 預設 backend；Mac 使用 AVFoundation。照片和影片不會存檔；註冊資料仍由既有唯讀 SQLite 載入。Pi 上的相機效能和辨識效果須在實際設備確認。

### Pi Cam 畫面與 SPI LCD 人臉辨識展示

目前接好的 LCD 使用 `fb_st7789v` 240×320／16 bpp framebuffer；`--lcd` 會在同一程序取得 Pi Cam 或 USB Cam 影格、執行 YuNet＋SFace、顯示人臉框與姓名或 `Unknown`。無臉與多人時不保留上一人的姓名。這是辨識展示模式，不會控制水泵，也不會儲存照片或影片。

若仍在執行先前的臨時相機預覽，先在 Pi 上停止它，再啟動辨識；相機不能讓兩個程序同時獨占：

```bash
kill "$(cat /tmp/pi_cam_lcd_preview.pid)"
cd ~/workspace/aiot-recognition
python3 live_recognize.py --camera-backend picamera2 --camera 0 --lcd --width 640 --height 480
```

按 Ctrl+C 結束並釋放相機。`--lcd` 與 `--headless` 不能同時使用；如果 framebuffer 的驅動、解析度或色深與上述實測設定不符，程式會報錯退出。LCD 仍可能有先前觀察到的少量水平撕裂，實際辨識更新率和顯示效果需以 Pi 真機測試為準。

若透過 SSH 讓展示在登出後繼續執行，可在上述目錄改用背景模式；停止時使用紀錄的 PID：

```bash
nohup python3 -u live_recognize.py --camera-backend picamera2 --camera 0 --lcd --width 640 --height 480 </dev/null >/tmp/pi_face_lcd.log 2>&1 &
echo $! > /tmp/pi_face_lcd.pid
kill "$(cat /tmp/pi_face_lcd.pid)"
```

此台實體 LCD 會把 framebuffer 的方向旋轉 180°；程式先把相機影格轉成適合 YuNet 辨識的正向，再於寫入 LCD 前旋轉已標註的畫面。2026-12-01 已在 Pi 上確認鏡頭正放時，畫面、人臉框及文字方向正常。

### USB Cam 與 LCD

2026-12-07 Pi 上的 USB Cam 可透過 `/dev/v4l/by-id/usb-Generic_USB2.0_PC_CAMERA-video-index0` 讀取；這個路徑比 `/dev/video0` 更適合開機服務。前景測試指令：

```bash
cd ~/workspace/aiot-recognition
python3 -u live_recognize.py \
  --camera-backend opencv \
  --camera-device /dev/v4l/by-id/usb-Generic_USB2.0_PC_CAMERA-video-index0 \
  --usb-mirror --lcd --width 640 --height 480
```

USB Cam 預設使用原始方向；這台 Pi 的實際鏡頭需加 `--usb-mirror`，2026-12-08 已由使用者確認左右方向正確。若鏡頭實體旋轉，可加 `--usb-rotate 90`、`180` 或 `270`（順時針）。方向調整在辨識前進行，畫面、人臉框與姓名會同向。橫向 USB 影像在直向 LCD 上保留完整比例，因此上下會有黑邊；使用者選擇保留完整視野。程式沒有數位放大或裁切；畫面中的人臉大小由鏡頭視角及拍攝距離決定。Pi Cam 的既有方向校正與滿版顯示不受影響。按 Ctrl+C 結束前景測試。

USB 畫面一度被觀察為偏藍、低彩度。實體 LCD 的紅／綠／藍／白色帶，以及中灰／暖膚色／淺米色均顯示正常；同一張原始 USB 照片在電腦上也偏暗，靜止畫面寫到 LCD 後同樣低彩度。直接交換紅藍通道使畫面更藍，提亮及增色試驗沒有明顯改善，兩者都未保留在程式中。2026-12-08 再次預覽時，使用者回報顏色比較正常；若場景仍偏暗，先調整現場照明、避免鏡頭朝向明亮背景。

### 開機待機畫面

`systemd/aiot-standby.service` 在每次開機時等待 `/dev/fb0` 與其尺寸資訊就緒，最多 30 秒，再呼叫現有 `LcdDisplay.show_standby()` 寫入水滴待機圖。它是單次服務，不使用 PIR、相機或出水硬體；LCD 初始化前可能短暫顯示面板預設白色。辨識服務啟用後，待機服務會先寫入畫面，再由辨識程序接手 LCD。

Pi 上安裝程式與 unit 後，可用以下指令管理：

```bash
sudo systemctl enable --now aiot-standby.service
systemctl status aiot-standby.service --no-pager
journalctl -b -u aiot-standby.service --no-pager
# 要重新寫入待機圖：
sudo systemctl start aiot-standby.service
# 要停用下次開機自動顯示：
sudo systemctl disable aiot-standby.service
```

服務失敗時，journal 會顯示 framebuffer 等待逾時、規格不符、圖檔讀取或寫入錯誤。寫入成功只證明資料送入 framebuffer；需觀察實體 LCD 確認畫面。

### 辨識與流量開機服務

服務定義在 `systemd/aiot-recognition.service`。它以 `user` 身分執行同一支程式，開機接手待機圖，PIR 觸發才開啟 USB Cam。穩定辨識一位已註冊者後釋放相機、暫停 PIR 喚醒，以 YF-S401 的本次脈波差更新流量畫面。水泵仍由另一台裝置處理，本程式不控制它。

Pi 未裝散熱風扇時，辨識服務使用 `--max-recognition-fps 8`，把相機開啟期間的影格處理速率限制在每秒最多 8 張；待機和裝水畫面的計時不受此參數影響。此設定降低辨識時的 CPU 負載，但 LCD 全白仍須以實體畫面及溫度觀察確認是否復發。

2026-12-08 的量杯紀錄見 [`docs/calibration.md`](../../docs/calibration.md)：前三次合併得到暫定係數 `4611.666666666667 脈波/L`，第四次獨立樣本的估計誤差為 +4.52%。開機 unit 使用 `--flow-estimate-config /home/user/workspace/aiot-recognition/flow.toml`；辨識交接後 LCD 顯示人臉資料庫姓名（Raiden／Maoz／Chris）、「裝水量」與本次 mL，Mac 可追蹤服務 journal 看同一個 mL 值。姓名在交接時固定，本次有水流時最後一個脈波後 7 秒結算；無脈波時仍等 20 秒再返回待機。數值仍是暫定估算，journal 與後端紀錄維持「估計」標記，`calibration_confirmed` 必須保持 `false`；正式校正通過後才切換 `--flow-config`。YF-S401 的實際子型號、量杯精度與有效量程仍需核對。PIR OUT 對 GND 的最高電壓仍未量測，先前無人時 GPIO27 曾持續讀高；YF-S401 經 GPIO5／Pin 29 的 Pi 端電位由使用者量測確認不超過 3.3V。執行服務不代表其他未量測的電氣條件已通過。

有水流的 mL 取水在停流 7 秒後固定水量，若一般上傳模式開啟則排入現有後端佇列；LCD 顯示「姓名／已裝 XX mL／掃碼追蹤喝水量」與 QR 15 秒，再回到水滴待機圖。之後水滴圖 10 秒、通用網站 QR 10 秒輪播。待機任一畫面遇到符合原有低位布防規則的 PIR 新觸發，立即顯示辨識啟動畫面並開鏡頭。停流 7 秒後又出水，不會補入剛結束的紀錄；原始脈波診斷模式仍等 20 秒，沒有 mL 完成畫面。QR 只含同 Wi-Fi 上 `https://172.20.10.14/dashboard` 的通用連結，不含個人資料或登入憑證；手機須登入自己的帳號，並信任 Caddy 的本地 CA 憑證。Pi IP 改變時，須同步修改 Caddy 與 unit 的 `--dashboard-url`。畫面顯示水量不表示資料庫已即時寫入，網站紀錄可能要稍後才出現；上傳模式 `off` 不會新增網站紀錄。

Pi unit 設定 `--pir-arm-low-seconds 1`：服務啟動或流量畫面回到待機後先顯示待機圖；PIR 須先連續低位 1 秒，之後新的高位才開相機，不把殘留高位當成新的偵測。2026-12-08 PIR 鎖上機體後實測：每次觸發後高位約 123 秒，回低後約 2.6–4 秒就可能再次觸發；舊值 3 秒會漏掉 2.6 秒的低位空檔，讓站在機台前的人一直停在待機圖，因此改為 1 秒。若拿掉此參數（等同 0），待機時只要高位就開相機，人仍在機台前時，流量畫面一結束就會立刻重新辨識。因 PIR 高位約 123 秒，人持續站在機台前時，流量畫面回待機後最久約 2 分鐘才等到下一次觸發；將 PIR 板上的延遲（Tx）旋鈕逆時針轉到最小可縮短這段等待。

Pi unit 也設定 `--no-face-standby-seconds 118`：PIR 偵測角度較廣，側邊經過的人也會觸發。PIR 開相機後若連續 118 秒沒偵測到任何人臉（已註冊與否皆算；每看到一次臉就重新計時），程式釋放相機、顯示待機圖，並在 journal 記錄 `[待機] 118 秒未偵測到人臉`；之後須等 PIR 連續低位 1 秒再重新觸發才會開相機，不會因殘留高位立即重開。118 秒依這顆 PIR 的實測時間挑選：觸發後高位約 123.7 秒、回低後約 2.6 秒不能再觸發，相機開啟到第一張影格約 0.6–3.7 秒；因此回待機後約 5–8 秒就能再由 PIR 開相機。若調整 PIR 延遲（Tx）旋鈕，需重新量測並調整此秒數。此參數須搭配大於 0 的 `--pir-arm-low-seconds`。Pi unit 另設定 `--recognized-hold-seconds 3`：同一位已註冊者經兩次有效比對後，保持單人臉 3 秒才交接至流量畫面。若無人時 PIR 仍產生新的高位，仍會喚醒相機，需從感測器延遲／靈敏度、安裝方向與接線找原因。

完成電氣量測後，先跑只顯示原始脈波的診斷指令；它不換算 mL，也不操作泵：

```bash
cd ~/workspace/aiot-recognition
python3 measure_flow_pulses.py --gpio 5
```

依 [YF-S401 校正程序](../../docs/calibration-protocol.md) 繼續記錄實際水路、量杯／秤與獨立驗證樣本。**不能把測試用的 500 pulses/L 或通用網路係數填入真機。** 使用 `flow.example.toml` 作格式範例，在 Pi 的同目錄建立不提交的 `flow.toml`，填入本件暫定係數 `4611.666666666667`，並保持 `calibration_confirmed = false`。`--flow-estimate-config` 只接受明確標為未確認的係數；LCD 標題為「裝水量」，log 與後端紀錄仍標示「估計」。`--flow-config` 只接受正式確認的係數。設定缺失或係數無效時，程式拒絕啟動 mL 模式。

```bash
# 目前 unit 為估計 mL 模式；服務啟動前須先建立 flow.toml：
sudo systemctl enable --now aiot-recognition.service
systemctl status aiot-recognition.service --no-pager
journalctl -u aiot-recognition.service -n 80 --no-pager
```

在 Mac 終端機追蹤新的 mL 輸出（不另開 GPIO 計數程式）：

```bash
ssh -tt user@rpi-final.local 'journalctl -fu aiot-recognition.service -n 0 -o cat'
```

辨識交接後會先印 `0 mL`，有新裝水量時約每秒印一次，結束時計入最後讀值。按 `Ctrl+C` 只停止 Mac 的 log 追蹤，不會停止 Pi 服務。

若要手動前景測試，先 `sudo systemctl stop aiot-recognition.service`，避免兩份程序同時佔用 LCD 或相機。服務管理與模擬出水結束：

```bash
sudo systemctl stop aiot-recognition.service
sudo systemctl start aiot-recognition.service
sudo systemctl disable --now aiot-recognition.service
sudo systemctl kill -s USR1 aiot-recognition.service
```

流量模式下，從辨識交接開始計時；mL 模式有脈波時，最後脈波後連續 7 秒沒有新脈波就結算本次水量，顯示完成 QR 15 秒，再回到 PIR 待機輪播。完全沒有脈波的 mL 流程及原始脈波診斷模式仍等 20 秒後回待機。每個新增脈波都會重新計時；讀到相同累積值不延後待機。雜訊脈波也可能延後待機，不能只靠計時判定實際出水。`SIGUSR1` 仍可在流量畫面提前返回待機，且不操作水泵。流量讀值異常時畫面顯示 `Flow error`，不再顯示有效 mL，也不因逾時自動清除錯誤；排除原因後人工重啟服務。若 USB Cam 未插上或讀影格失敗，程式會顯示 `Camera error` 並留下 journal 訊息；請確認裝置別名仍存在，檢查其他程序是否占用相機，再重啟服務。長時間連續錯誤會被 systemd 啟動頻率限制暫停，排除原因後可執行 `sudo systemctl reset-failed aiot-recognition.service` 與 `sudo systemctl start aiot-recognition.service`。

### 一般取水紀錄上傳

服務以 `--water-report-config water-report.toml` 讀取私有設定，格式見 `water-report.example.toml`。`mode = "normal"` 時，辨識成功後將 `people.id` 固定為本次 `face_person_id`：1 → `rytsai`、3 → `jmtsai`、7 → `cychen`，由後端依帳號綁定寫入本人資料；沒有有效脈波不建立紀錄。mL 模式最後脈波後 7 秒，先將固定 `session_id`、mL、脈波與 UTC 時間存進本機 SQLite 待送佇列，再由背景執行緒 POST loopback API。網路暫斷會重試，重啟後補送；永久 4xx 錯誤保留供排查。暫定係數的紀錄標成「估計」，網站統計也會提示。

建立 `water-report.token`（內容需與後端 `DEVICE_API_TOKEN` 相同）及 `water-report.toml` 時，檔案權限設為 `600`，不要提交到 Git。校正／清洗測試時將 `mode` 改為 `off` 並在完全停水後重啟服務，測試不會新增個人飲水紀錄。恢復一般取水時改回 `normal`，待送紀錄會繼續補送。可用 `journalctl -fu aiot-recognition.service -o cat` 查看 `已排入待送佇列` 與 `delivered`；實際帳號紀錄以後端 SQLite 和網站查詢為準。

### PIR 感測到移動後才啟動辨識

照片中的三腳、兩顆橘色旋鈕的板子屬 PIR 人體移動感測器，與圓柱形 E18-D80NK 反射式感測器不同。此模式把 PIR 當作**喚醒提示**；它不辨識人，也不授權出水。以下接線是本次使用者回報的配置，必須以實物板上 `VCC`、`OUT`、`GND` 標示核對，不依板子的左右位置猜腳位。

| PIR 接點 | Pi 5 實體接腳 | 用途／啟用條件 |
| :--- | :--- | :--- |
| VCC | Pin 2 | 5V 供電；先核對板上標示與實物規格 |
| OUT | Pin 13 | GPIO27／BCM27 輸入；接回 Pi 前須量測對 GND 的最高電壓 ≤3.3V |
| GND | Pin 14 | GND；與 Pi 共地 |

目前使用者尚未量測 OUT 電壓，且手邊沒有三用電表。2026-12-01 曾在 Pi 上短時間試跑，GPIO27 於後續兩分鐘取樣均為高電位，但**數位高低讀值不能確認實際電壓，電氣相容性仍待驗證**。在確認前，應先關機並把 PIR OUT 與 Pi GPIO27 斷開；這項接線風險與服務是否啟動無關。量測時只保留 PIR 供電與共地，重新通電後量測上電初期、無動作與觸發時的 OUT 對 GND 電壓。若高於 3.3V，須先完成相容的電位轉換，不能直接接 Pi GPIO。

驗證完成後，在 Pi 的辨識工作目錄手動啟動；`--pir-gpio` 使用 BCM 編號：

```bash
cd ~/workspace/aiot-recognition
python3 live_recognize.py \
  --camera-backend picamera2 --camera 0 --lcd \
  --width 640 --height 480 \
  --pir-gpio 27 --pir-hold-seconds 30 --pir-arm-low-seconds 1 \
  --no-face-standby-seconds 118 --recognized-hold-seconds 3
```

待機時 LCD 顯示白底「小水滴／AIoT Smart Dispenser／STANDBY / 待機中」畫面，相機不開啟。PIR 輸出高電位時開相機並顯示即時人臉框／姓名。相同單臉、相同 `people.id` 經兩次有效比對後，若再維持 Pi 服務設定的 3 秒且期間沒有無臉、多人、Unknown 或換人，程式會清除即時身分觀測、釋放相機。**未帶流量參數的舊展示模式**此時顯示 `Waiting for water stop`；帶 `--flow-raw-gpio` 顯示姓名及脈波數；帶 `--flow-estimate-config` 顯示姓名及暫定 mL；帶有效 `--flow-config` 顯示姓名及正式校正 mL。LCD 的 mL 畫面標題都為「裝水量」。交接後即使 PIR 持續高電位也不會重新開相機。若一直未辨識成功，則仍於 PIR 回到低電位後保持 30 秒才關相機；板上延遲旋鈕會影響這段時間的起點。帶 `--no-face-standby-seconds 118` 時，連續 118 秒沒有任何人臉就關相機回待機。

出水控制尚未整合到本機。展示時可在**另一個連到 Pi 的 SSH 終端**執行 `sudo systemctl kill -s USR1 aiot-recognition.service`，提前結束本次流量畫面；無流量參數的舊展示模式仍須手動送出此訊號。只有進入 `Waiting for water stop` 或流量畫面後送出的命令有效。返回待機後，Pi unit 須先看到 GPIO27 連續低位 1 秒，才會接受下一次高位喚醒；持續高位不會立即重新開相機。這個命令不會啟動或停止水泵。按 Ctrl+C 可停止並清理資源；PIR 或相機讀取故障會顯示錯誤並退出。

未加 `--pir-gpio` 時仍是原本的持續辨識模式。PIR 待機及辨識完成後的等待可降低相機負載；若 PIR 長時間保持觸發且一直沒有有效辨識，相機仍會持續運作，須觀察 Pi 溫度。

2026-12-01 Pi 試跑時，辨識完成與手動恢復的兩輪畫面皆已由使用者確認；但無人辨識時 GPIO27 仍持續讀到高電位，背景程序曾讓 Pi 升至 59.3°C，因此已停止背景程序。2026-12-07 與 2026-12-08 取樣時 GPIO27 仍曾持續高位。辨識服務已啟用開機自啟；要長時間無人值守前，仍須查明 PIR 持續高位的原因並量測 OUT 對 GND 電壓。若 LCD framebuffer 有待機圖但面板完全沒有背光，須斷電核對 LCD VCC、LED 與 GND 供電接線，不能把 framebuffer 寫入成功當成實體顯示成功。

## 與飲水控制專案的界線

辨識層的 `Face Store` 會唯讀載入既有 `people.id`、姓名與 SFace 特徵；`IdentityObservation` 對單一已辨識人臉輸出 `person_id`、原始 cosine 分數、狀態及影格擷取的單調時間。多人、Unknown、無臉及相機錯誤不帶 `person_id`。可程式化呼叫 `live_recognize.main(..., observation_sink=...)` 接收這些觀測；接收函式必須非阻塞。GUI 姓名顯示仍使用短期平滑結果，送給控制端的觀測依當前新辨識結果建立。

這裡的 `person_id` 是人臉資料庫的 `people.id`，不是網站帳號的 `users.id`。本機綁定命令與 `IdentityProvider` 已在 P1-T03 建立；只有單一已知、未過期且綁定至啟用帳號的觀測才會得到 `user_id`。本辨識工具不控制泵、API 或網站；選用 PIR／流量模式才讀 GPIO。MacBook 軟體測試不代表 Raspberry Pi 5 相機效能、OpenCV/ONNX 相容性或 GPIO 已驗證。
