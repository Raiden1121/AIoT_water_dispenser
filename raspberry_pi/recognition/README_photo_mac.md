# Mac 照片註冊與辨識：YuNet + SFace

## 前提
- 在 `AIoT_water_dispenser` 專案根目錄啟用 `.venv`，確認能 `import cv2`。
- 已將 YuNet/SFace `.onnx` 模型放入 `raspberry_pi/recognition/models/`。
- 本套檔案請放在 `raspberry_pi/recognition/`，**不會覆蓋原本程式**。

## 準備照片

```bash
cd ~/Desktop/AIoT_water_dispenser
source .venv/bin/activate
cd raspberry_pi/recognition
mkdir -p photos/A01 photos/A02 photos/test data
```

將每人 5～10 張照片放在 `photos/A01`、`photos/A02`（JPG、PNG），未參與註冊的測試照片放在 `photos/test`。
每張照片只應有一張臉。iPhone HEIC 照片可先用 macOS 預覽程式轉 JPG 或 `sips -s format jpeg input.HEIC --out output.jpg`。

## 註冊

```bash
python enroll_photos.py --name A01 --photos photos/A01
python enroll_photos.py --name A02 --photos photos/A02
```

資料庫產生於 `data/faces_sface.sqlite3`。對相同 `--name` 再註冊，會**替換該人的原有特徵**。

## 辨識新照片

```bash
python recognize_photo.py --image photos/test/A01_test.jpg
```

可調整門檻：

```bash
python recognize_photo.py --image photos/test/A01_test.jpg --threshold 0.55
```

門檻預設 `0.50`，不是普遍適用的最適數值。請用多位已註冊者與未註冊者進行測試。

## 後續搬到 Raspberry Pi 5

將 `data/faces_sface.sqlite3` 及本套對應辨識程式搬過去，Pi 必須使用相同的 YuNet、SFace 模型及特徵比較方式。
**注意：此資料庫使用 YuNet + SFace 特徵格式；不能假定舊版 LBPH 程式或任意 `app.py` 可直接讀取。** 現有 Pi 控制介面尚未實作；資料庫整合按 [Phase 1 人臉與身分計畫](../../docs/superpowers/plans/2026-11-21-01-identity.md) 進行，並保持既有人臉資料唯讀。

## 隱私與安全

請先徵得照片提供者同意，資料請存於可信任的私人電腦，不要提交 `photos/` 和 `data/*.sqlite3` 至公開 GitHub。這只是身分辨識原型，尚不具活體防偽能力，不能拿來單獨保護高風險操作。
