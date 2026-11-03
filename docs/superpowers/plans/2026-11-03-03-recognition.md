# 人臉辨識 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use `superpowers:subagent-driven-development` or `superpowers:executing-plans` to implement this plan task by task. Checkboxes track execution.

**Goal:** 在受控展示環境辨識已建檔成員，並將未知、多人或攝影機故障可靠地轉為訪客。

**Architecture:** USB 攝影機讀取、臉部偵測、LBPH 預測、標籤對應分成獨立模組。管理員在 Pi 本機建檔與訓練；控制程序只消費有時效的 `user_id | None`，不直接處理影像。

**Tech Stack:** Python、OpenCV contrib 的 LBPH、USB 攝影機、pytest；依第 00 階段確認攝影機和 Pi OS 後鎖定相容版本。

**Spec:** [智慧飲水系統設計](../specs/2026-11-03-water-dispenser-design.md)

## Global Constraints

- 管理員建檔的樣本與模型只存 Pi 本機受限的 `data/face/`，不進版本庫或網站。
- 相機不可用、零張臉、多張臉、模型未訓練、過期結果與低可信預測均回傳 `None`（訪客）。
- 辨識只用於出水歸屬；網站登入仍需密碼。第一版不宣稱可在開放場所可靠辨識。
- 沒有第 00 階段的穩定影像與固定站位測試，不把演算法測試當實機驗收。

## Review Focus

測試無攝影機、空影格、多張臉、已停用成員標籤、上一位成員的過期結果五種情況，皆不得沿用或錯指派身分。

---

### Task 1：攝影機與辨識介面

**Files:** Create `raspberry_pi/recognition/camera.py`, `raspberry_pi/recognition/detector.py`, `raspberry_pi/recognition/recognizer.py`, `raspberry_pi/recognition/__init__.py`; Test `tests/recognition/test_recognizer.py`。

**Interfaces:** `Camera.read_frame() -> ndarray | None`; `FaceDetector.detect(frame) -> list[FaceCrop]`; `LBPHRecognizer.predict(crop) -> tuple[int, float] | None`; `IdentityProvider.current_user_id(now_monotonic: float) -> int | None`. `IdentityProvider` checks current active user via `get_user_by_face_label()` from the data plan and expires recognition after 2 seconds.

- [ ] 先以固定影像／假攝影機測試空影格、無臉、多臉、未達門檻、已停用成員和 2 秒過期結果皆回訪客；確認 `pytest tests/recognition/test_recognizer.py -q` 因介面缺少而失敗。
- [ ] 用 OpenCV 臉部偵測與 LBPH 實作；辨識門檻由 Task 2 的現場驗證產生，不能使用 library 預設值宣稱已校正。輸出只包含使用者 ID，不回傳原始影像給控制程序。
- [ ] 跑 `pytest tests/recognition/test_recognizer.py -q` 與 `pytest -q`；在 Pi 上對實際 USB 攝影機另記錄擷取率與錯誤。

### Task 2：管理員建檔、訓練與刪除

**Files:** Create `raspberry_pi/recognition/enroll.py`, `raspberry_pi/recognition/model_store.py`; Test `tests/recognition/test_enroll.py`; update `docs/calibration.md`。

**Interfaces:** 本機 CLI 提供 `enroll USERNAME`、`retrain`、`remove USERNAME`。`enroll` 只針對資料庫存在且啟用的帳號，採集 20 張有效單人臉樣本；`remove` 刪除樣本、重訓模型並清除 `face_label`。

- [ ] 先測試不存在帳號、零張或多張臉、樣本不足、重訓與刪除後的標籤對應；確認測試先因功能缺少而失敗。
- [ ] 實作本機樣本存取、LBPH 訓練與模型版本更新；檔案權限限制於管理員，不把臉部影像加入資料庫、日誌或網站。
- [ ] 跑 `pytest tests/recognition -q` 與 `pytest -q`；在固定站位分別測已建檔三位成員與至少一位未建檔者，每人／訪客各 10 次，記錄辨識成功、拒識與錯指派數。以**訪客不被指派到成員**為門檻優先條件；若無法兼顧，先調整光線、站位或方法並更新設計。

### Task 3：與控制程序接合

**Files:** Modify `raspberry_pi/control/service.py`; Test `tests/recognition/test_control_identity.py`。

**Interfaces:** 攝影機工作者在背景更新最近一次辨識結果；控制程序只在開始出水時取一次不阻塞的 `current_user_id()` 並凍結本次身分。攝影機故障回 `None`，由控制程序依杯子／水位條件決定是否訪客出水。

- [ ] 先測試身分在出水中變更不改寫本次事件、攝影機故障仍可訪客出水、訪客事件不保存；確認單項測試先失敗。
- [ ] 以背景攝影機工作者接合身份提供者；工作者失敗時清除舊結果，不讓影像處理阻塞控制迴圈的停泵檢查。
- [ ] 跑 `pytest tests/recognition tests/control -q` 與 `pytest -q`；再於 Pi 實機做已建檔與攝影機中斷的帶水驗收，獨立記錄結果。
