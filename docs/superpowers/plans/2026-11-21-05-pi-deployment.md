# Phase 5：Raspberry Pi 5 部署 Implementation Plan

> **僅供未來逐 Task 實作。** 部署服務在 P6 硬體停泵關卡通過前保持 Mock／`SAFE_OFF`，不得因 systemd 成功啟動就連接實體泵。

**Goal：** 在 Pi 5 8GB 上驗證 Raspberry Pi OS、ONNX、USB Camera、GPIO/SPI 函式庫相容性，並建立重啟後仍安全的服務啟動方式。

**Architecture：** Pi 上辨識工作程序、獨占 GPIO 的控制服務、唯讀 FastAPI 網站分離。無頭辨識只發布最新、帶時間戳的觀測；systemd 重啟不沿用舊身分或泵命令，先復原未完成 session 並進 `SAFE_OFF`。

**Tech Stack：** 64-bit Raspberry Pi OS、Python venv、OpenCV YuNet + SFace ONNX、FastAPI、systemd；GPIO Zero／lgpio 與 SPI 驅動僅在真機確認後固定。

**Spec：** [總計畫](2026-11-21-aiot-water-dispenser-implementation.md)第 4、5、9、10 節；[Phase 1](2026-11-21-01-identity.md)、[Phase 3](2026-11-21-03-simulated-control.md)及[Phase 4](2026-11-21-04-web.md)的已測介面。

## Global Constraints

- Mac 的 Python 3.14.7／OpenCV 5.0.0 成功載入模型不能證明 Pi 相容。
- Pi 作業系統、Python、OpenCV、FastAPI、GPIO/SPI 版本只在真機測過後鎖定。
- 控制服務不得因網站或辨識程序啟動慢而跳過 `SAFE_OFF`；舊 session 不自動續抽。
- P6-T01 未通過之前，systemd 不允許啟用 Real Pump Port。
- 相機故障／拔除發布無效身分，不得保留上一張臉。

## Review Focus

1. Pi 上 OpenCV 可 import 但 ONNX API 不可用：P5-T01 要實際建立 YuNet 與 SFace 物件。
2. USB Camera 開啟成功卻影格失敗：P5-T02 測連續失敗與拔除。
3. 推論慢導致安全控制 loop 延遲：P5-T02 量 p95、CPU，P5-T03 分離程序。
4. systemd 重啟沿用舊狀態檔或 session：P5-T03 測 `SAFE_OFF` 與 recovery。
5. GPIO 函式庫對 Pi 5 不相容：P5-T01 只驗能力，不直接接馬達。

## 檔案責任圖

| 檔案 | 責任 |
| --- | --- |
| `pyproject.toml` | 實測後的 Python 依賴與版本範圍 |
| `docs/deployment.md` | Pi OS、venv、模型、相機、GPIO/SPI 檢查步驟與版本表 |
| `raspberry_pi/recognition/worker.py` | 無頭取影格、單人辨識、最新結果通道 |
| `raspberry_pi/recognition/benchmark.py` | Pi 推論負載、FPS、延遲與相機失敗測量 |
| `raspberry_pi/main.py` | 控制服務啟動、自檢與退出次序 |
| `deploy/aiot-control.service`、`deploy/aiot-web.service` | 分離服務、最小權限、自動重啟 |
| `docs/runbook.md` | 啟停、備份、故障鎖定與復原操作 |

### Task P5-T01：Pi OS 與套件相容性

**目的與需求：** 得到可重現的 Pi 環境，不把 Mac 相容結果當真機證據。

**相依：** Phase 1～4 的可運行軟體。**實體硬體：** Pi 5 需要。**MacBook：** 只能準備版本檢查腳本與文件。

**檔案：** 修改 `pyproject.toml`；新增 `docs/deployment.md`、`tests/deploy/test_environment.py`。

**輸入 → 輸出：** Pi OS 映像、USB Camera、兩個既有 ONNX 模型與依賴 → 已實測的 OS／Python／套件版本表和環境測試結果。

- [ ] **Step 1：建立環境檢查測試。** 在不接 GPIO 輸出的情況下檢查 `cv2.FaceDetectorYN`、`cv2.FaceRecognizerSF` 可建立兩個模型，FastAPI 可 import，Pi 5 對應 GPIO pin factory 與 SPI 裝置可用。
- [ ] **Step 2：記錄基線。** Pi 上執行 `cat /etc/os-release`、`python3 --version`、`uname -m`；記 64-bit OS、Python 與 Pi 型號。用 venv 安裝專案依賴，避免系統 Python 污染。
- [ ] **Step 3：跑環境測試。** 執行 `python -m unittest discover -s tests/deploy -v`；失敗先記第一個不相容 API／套件，不在程式中猜版本或替換 YuNet/SFace。
- [ ] **Step 4：固定組合。** 將真正通過的套件版本與安裝方式寫進 `docs/deployment.md`、`pyproject.toml`；記模型檔路徑與雜湊但不複製私有特徵。

**DoD：** Pi 5 64-bit OS 上兩個模型能載入、環境測試通過，有可重現版本與安裝流程；此時仍不宣稱攝影機效能或 GPIO 安全。

**風險與應對：** Pi 可用 OpenCV wheel／apt 套件與 Mac 不同；先確認官方 API 與模型載入，再選相容來源並記錄實測版本。

### Task P5-T02：USB Camera、無頭辨識與效能

**目的與需求：** 將 Mac GUI 辨識核心接成可在 Pi 背景運作的工作程序，測得不會拖垮安全控制的負載。

**相依：** P5-T01、P1-T03。**實體硬體：** Pi 5 與 USB Camera 需要。**MacBook：** 可用假影格測 worker 協定，不能驗 Pi 效能。

**檔案：** 新增 `raspberry_pi/recognition/worker.py`、`raspberry_pi/recognition/benchmark.py`、`tests/recognition/test_worker.py`、`docs/performance.md`。

**輸入 → 輸出：** PIR 喚醒提示、USB 影格、Face Store → 容量 1 的最新 `IdentityObservation` 通道與 FPS／延遲／CPU 報告。

- [ ] **Step 1：先寫 worker 測試。** 假影格流依序回單人、多人、無影格、相機錯誤；斷言最新值覆蓋舊值，時間戳取影格時間而非結果發送時間，錯誤使身分立即無效。
- [ ] **Step 2：驗證紅燈。** 執行 `python -m unittest discover -s tests/recognition -v`；新 worker 測試預期失敗。
- [ ] **Step 3：實作無頭工作程序。** 沿用 YuNet + SFace 模型、門檻與既有特徵；PIR 只喚醒／降低閒置頻率，不代替單人身分判斷；沒有 GUI 視窗，通道非阻塞寫最新結果。
- [ ] **Step 4：Pi 實測。** 以 `python -m raspberry_pi.recognition.benchmark --camera 0 --seconds 60` 在固定光線、至少兩種解析度測 FPS、p95 身分等待時間、CPU 及相機拔除；記 USB 裝置識別與失敗次數。
- [ ] **Step 5：決定排程。** 若推論使控制 loop 逾時，降低辨識頻率或解析度，不讓工作程序持有 GPIO，也不延長身分租約來掩蓋慢影格。重跑辨識測試與 benchmark。

**DoD：** Pi 上無頭辨識能輸出帶穩定 ID／時間戳的觀測；相機失敗即清舊結果；效能報告可重現，控制程序仍能按週期運作。

**風險與應對：** 少量樣本或光線變化造成誤認；保留 Unknown 與多人拒絕，辨識率由 P8 現場受控資料集另驗。

### Task P5-T03：自動啟動、重新啟動與故障恢復

**目的與需求：** Pi 重開機後服務可恢復顯示和資料查詢，但泵維持斷開且不續抽。

**相依：** P5-T01、P3-T03、P4-T02。**實體硬體：** Pi 最終驗收需要。**MacBook：** 可用 Mock 測啟動順序。

**檔案：** 新增 `raspberry_pi/main.py`、`deploy/aiot-control.service`、`deploy/aiot-web.service`、`docs/runbook.md`、`tests/deploy/test_startup.py`。

**輸入 → 輸出：** 設定、應用 DB、辨識 worker、systemd → `SAFE_OFF` 自檢後的控制程序與唯讀網站；錯誤時故障鎖定。

- [ ] **Step 1：先寫啟動測試。** 缺設定、未校正安全值、DB 不可用、worker 不在、舊狀態快照與殘留 `running` session 均不得輸出泵 on；重啟後 `running` 轉 `interrupted`。
- [ ] **Step 2：驗證紅燈。** 執行 `python -m unittest discover -s tests/deploy -v`，預期啟動器尚無而失敗。
- [ ] **Step 3：實作啟動次序。** 先把泵 Port 關閉／未授權，讀設定、開 DB、復原未完成事件、自檢後才允許狀態機進 `IDLE`；P6-T01 未通過時只能 Mock／`SAFE_OFF`。控制與 Web 採不同使用者與檔案權限，Web 無 GPIO 權限。
- [ ] **Step 4：寫 systemd 與 runbook。** 設 `Restart`、工作目錄、venv、受限資料目錄與日誌；記人工停泵、備份、鎖定故障排除、移杯和重設步驟。
- [ ] **Step 5：驗證。** Mock 測試通過後在 Pi 安裝服務，執行 `systemctl status aiot-control aiot-web`、重開機與強制終止測試；記結果。硬體泵仍保持斷開，真機停泵由 P6-T01 驗證。

**DoD：** 自動啟動可重現；缺任何安全前提停在 `SAFE_OFF`；Web 可離線查已存資料，沒有自動續抽。

**風險與應對：** systemd `Restart=always` 可能造成意外重入；每次控制程序重啟都要重新自檢、移杯並重設硬體鎖定，不能沿用舊啟泵命令。
