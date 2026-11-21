# 人臉辨識工具

本目錄目前有一套**本機 YuNet + SFace 測試工具**：照片註冊、單張照片辨識，以及使用攝影機的即時辨識。模型在本機 CPU 執行，不呼叫雲端服務。即時程式不會儲存相機照片或影片，也不會控制水泵、GPIO、API 或網站。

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

## 搬到 Raspberry Pi 5

將下列檔案放到 Pi 的同一個 `raspberry_pi/recognition/` 目錄結構：

- `live_recognize.py`、`face_photo_utils.py`
- `models/face_detection_yunet_2023mar.onnx`
- `models/face_recognition_sface_2021dec.onnx`
- 私人資料庫 `data/faces_sface.sqlite3`

在 Pi 上安裝支援 `cv2.FaceDetectorYN` 與 `cv2.FaceRecognizerSF` 的 OpenCV 版本，先用下列命令確認相機 index，再調整解析度或辨識門檻：

```bash
python raspberry_pi/recognition/live_recognize.py --camera 0 --width 640 --height 480
```

Linux 使用 OpenCV 預設攝影機 backend；Mac 使用 AVFoundation。Pi 的 USB 攝影機通常從 index `0` 開始，實際 index 依接線與系統裝置順序確認。Pi 上的 Python/OpenCV 相容性和相機效能尚須在實際設備驗收；Mac 測試結果不代表 Pi 硬體驗收完成。

## 與飲水控制專案的界線

這是現有的本機辨識原型；目前仍不輸出應用程式 `user_id`，也不控制泵、GPIO、API 或網站。將 YuNet + SFace 接入控制流程的身分規則與失敗處理，已列在 [Phase 1 人臉與身分計畫](../../docs/superpowers/plans/2026-11-21-01-identity.md) 及 [系統架構](../../docs/architecture.md)；介面實作尚未開始，Pi 相機與辨識效能也尚未驗證。
