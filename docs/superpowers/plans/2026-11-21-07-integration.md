# Phase 7：完整系統整合與故障復原 Implementation Plan

> **僅供未來逐 Task 實作。** 真機接泵須先通過 P6-T01 硬體停泵關卡；整合順序固定為 Mock、無水假負載、短時帶水、完整出水。

**Goal：** 將 Pi USB Camera 辨識、身分、杯位、水位、流量、泵、LCD、SQLite 與網頁串成一對一的安全取水流程。

**Architecture：** 辨識工作程序發最新且帶時間戳的觀測；控制程序獨占 Real Hardware Port 和出水 session repository；FastAPI 只讀 DB 及控制程序原子發布的狀態快照。故障優先於一般停水，重啟先復原未完成 session，再進 `SAFE_OFF`。

**Tech Stack：** Python 程序間最新值通道、SQLite、原子檔案替換、FastAPI、`unittest`、Pi 實測紀錄。

**Spec：** [總計畫](2026-11-21-aiot-water-dispenser-implementation.md)第 4、6、7、9、10、14 節；Phase 1～6 的介面與安全關卡。

## Global Constraints

- 馬達和 GPIO 只有控制程序可碰；網站服務使用不具 GPIO 權限的帳號。
- 任何啟泵前須有有效單人 `IdentityDecision`、安全快照、已成功建立的唯一 DB session 及硬體安全放行。
- 出水中固定 `user_id`；後續人臉換人／消失不改本次歸屬，也不單獨停泵。
- 停泵命令優先於資料庫結算、LCD 更新及網站推送；寫入失敗不得顯示「已儲存」。
- 重啟、故障或停水後不自動續抽；必須移杯並按故障復原流程重設。

## Review Focus

1. 跨程序舊辨識結果可能在新攝影機影格之前到達：P7-T01 以擷取時間與序列拒絕倒退／過期觀測。
2. LCD 或 Web 更新慢時泵仍開著：P7-T01/T02 測顯示程序卡住仍按時停泵。
3. 原子狀態檔在重開機後殘留「出水中」：P7-T02 用 boot ID、更新時間與 TTL 判 offline。
4. DB 停後結算失敗卻被網站計入：P7-T03 保持未完成且標故障。
5. 感測器故障與水位到線同時發生，正常完成不應蓋掉故障：P7-T03 測故障優先順序。

## 檔案責任圖與跨程序契約

| 檔案 | 責任 |
| --- | --- |
| `raspberry_pi/main.py` | 啟動控制程序、接辨識工作程序與 Port，不讓網站進入 GPIO |
| `raspberry_pi/control/service.py` | 控制迴圈、先建 session 後開泵、先停泵後結算 |
| `raspberry_pi/control/status.py` | `StatusSnapshot` 原子發布、序列與 boot ID |
| `raspberry_pi/api/status.py` | 唯讀快照、TTL 與角色過濾；過期顯示 offline |
| `raspberry_pi/control/recovery.py` | 重啟、故障鎖定與人工重設條件 |
| `web/static/app.js` | 網頁輪詢狀態與故障顯示 |

狀態快照至少有 `boot_id`、遞增 `sequence`、`updated_monotonic`、`updated_at_utc`、`state`、`pump_commanded_on`、`fault_code`、`current_volume_ml`、可空 `active_user_id`。只有管理員可取得其他人的姓名；一般使用者狀態僅顯示自己的姓名或泛稱。網站不把舊快照當實際馬達供電證據；實體電源是否導通以 P6 量測為準。

### Task P7-T01：相機至唯一取水事件的完整流程

**目的與需求：** 證明各模組按依賴順序工作，沒有「先啟泵、後建檔」或跨人記錄。

**相依：** P5-T03、P6-T02～T05，且 P6-T01 假負載關卡已通過。**實體硬體：** 最終驗收需要。**MacBook：** 可用 Mock 完成整合測試。

**檔案：** 修改 `raspberry_pi/main.py`、`raspberry_pi/control/service.py`；新增 `tests/integration/test_full_flow.py`。

**輸入 → 輸出：** Pi worker 的 `IdentityObservation`、Real/Mock `SensorSnapshot`、硬體放行 → 泵命令、LCD 狀態、同一 UUID 的 SQLite session 與停泵原因。

- [ ] **Step 1：先寫 Mock 全流程測試。** PIR 提示→單一有效身分→放杯穩定→有效水位→DB `running`→泵 on→到線泵 off→DB `completed`；斷言一個 UUID、一位 `user_id`、順序正確。
- [ ] **Step 2：寫拒絕與時序測試。** Unknown／多人不建 session；舊影格或序列倒退不啟泵；出水中換臉仍屬初始使用者；移杯停泵且同杯不重啟。
- [ ] **Step 3：驗證紅燈並串接。** 先跑 `python -m unittest discover -s tests/integration -v`；控制程序非阻塞讀容量 1 的最新辨識結果，按 P3 `Controller` 與 repository 流程執行。
- [ ] **Step 4：逐層真機接合。** 在 P6-T01 通過後，先無水假負載測完整流程，再人工監看短時帶水，最後指定杯完整出水；每階段記控制狀態、泵電源、脈波、DB 與 LCD。
- [ ] **Step 5：綠燈與一對一核對。** 重跑整合測試；真機每次出水應對一筆且只有一筆事件，Unknown／多人沒有事件或啟泵，並記實測錯誤。

**DoD：** Mock 與真機均有從攝影機到 DB 的證據；同一次出水只記一筆、身份固定、先停泵後結算；真機關卡與 Mac 測試分開標示。

**風險與應對：** 跨程序延遲可能讓舊身分越過啟泵門檻；每筆觀測帶單調時間與序列，控制只收當前有效結果。

### Task P7-T02：控制狀態、LCD 與網頁同步

**目的與需求：** 三處顯示一致的關鍵狀態，且控制或顯示服務失效時呈現離線／故障而不是舊「出水中」。

**相依：** P7-T01、P4-T03。**實體硬體：** Pi 最終驗收需要。**MacBook：** 可用 Mock 測狀態快照與權限。

**檔案：** 新增 `raspberry_pi/control/status.py`、`raspberry_pi/api/status.py`、`tests/integration/test_status.py`；修改 `web/static/app.js`。

**輸入 → 輸出：** 控制狀態轉移與心跳 → 原子狀態快照、LCD 顯示與 Web `/api/device/status`；過期轉 offline。

- [ ] **Step 1：先寫快照測試。** 完整寫入後 reader 才看到新序列；半寫檔不被讀到；`boot_id` 不符、時間倒退或超過 TTL 均判 offline。
- [ ] **Step 2：寫權限和故障測試。** 一般使用者不見其他人的姓名；控制程序停止、網站停止、LCD 工作程序卡住時，控制仍能停泵；網頁顯示 offline 或顯示故障。
- [ ] **Step 3：驗證紅燈並實作。** 先跑 `python -m unittest discover -s tests/integration -v`；控制程序在狀態轉移及定期心跳以暫存檔＋`os.replace` 發布快照；API 只讀並過濾。
- [ ] **Step 4：真機比對。** 每一重要狀態 `IDLE/ARMING/DISPENSING/COOLDOWN/FAULT/offline` 核對 LCD、網頁、控制日誌與實際泵電源；網站輪詢不能使控制 loop 超時。
- [ ] **Step 5：綠燈。** 重跑整合測試，記 Pi 畫面與狀態對照表。

**DoD：** LCD 與 Web 可表達相同安全狀態；Web 讀到過期檔會離線；網站無 GPIO 權限，顯示故障不阻塞停泵。

**風險與應對：** 單調時鐘跨重啟不可直接比較；快照必須含 boot ID，reader 用相同 boot 的時間戳或檔案新鮮度判定。

### Task P7-T03：故障鎖定與重啟復原

**目的與需求：** 系統異常時立即停泵、記錄未完成與故障，排除後也不自動恢復出水。

**相依：** P7-T01、P7-T02。**實體硬體：** Pi 最終驗收需要。**MacBook：** 可做故障模擬。

**檔案：** 新增 `raspberry_pi/control/recovery.py`、`tests/integration/test_recovery.py`；修改 `raspberry_pi/api/repository.py`、`raspberry_pi/main.py`。

**輸入 → 輸出：** 相機、感測器、DB、控制程序與電源故障 → 泵 off、`fault_events`、`interrupted` session、人工排除／移杯／重設流程。

- [ ] **Step 1：先寫故障優先測試。** 同一快照既到停水線又有感測錯誤，結果為故障／未完成而非 `completed`；DB 寫入失敗先停泵；未完成事件不進統計。
- [ ] **Step 2：寫重啟測試。** 控制程序重啟與 Pi 重新上電後舊泵命令失效；殘留 `running` 變 `interrupted/volume_ml=NULL`；未移杯或硬體鎖定未解除時仍 `SAFE_OFF/FAULT`。
- [ ] **Step 3：驗證紅燈並實作。** 先跑 `python -m unittest discover -s tests/integration -v`；實作故障碼優先順序與復原條件，所有重設經人工命令及重新自檢，不從 API 提供遙控啟泵。
- [ ] **Step 4：真機故障表。** 逐項演練相機拔除、HC 無回波、E18 斷線／無效、YF 無脈波、DB 不可寫、控制程序強制終止／卡住、Pi 斷電、實體停泵；記泵電源切斷時間及無自動續抽。
- [ ] **Step 5：綠燈與復原演練。** 整合測試通過；故障排除後移杯、人工重設、重新自檢，再用新 UUID 開始，不恢復舊 session。

**DoD：** 故障優先、停泵、未完成排除統計與人工復原均有 Mock 和真機證據；沒有任何自動續抽路徑。

**風險與應對：** 感測器斷線可能看似穩定值；P6-T02/T03 必須對每種實物訊號核對斷線可觀測性，無法辨識時加硬體診斷或阻止帶水。
