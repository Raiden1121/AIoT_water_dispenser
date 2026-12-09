# Pi 水流量寫入後端計畫（2026-12-09 已確認範圍）

## 現況與目標

2026-12-08 實機查核：`aiot-recognition.service` 與 `aiot-web.service` 都是 `active`，`GET http://127.0.0.1:3001/api/health` 回報資料庫已連線。Pi 辨識服務以 `--flow-estimate-config` 計算並在 LCD／journal 顯示 mL；`live_recognize.py` 結束時計算量後只印 log，沒有呼叫後端。後端已有受 `X-Device-Token` 保護的 `POST /api/water-records`、`water_records` 資料表與個人紀錄／統計查詢。實機後端 DB 目前 40 筆均屬 `demo`，先前 journal 的 262.4 mL 沒有對應資料列。

目標：一般取水辨識成功後，以該次 YF-S401 脈波換算的最終 mL 建立**一筆**對應使用者的後端紀錄，網站可查到；網路暫時故障時不丟失已完成事件，也不因重送重複計入。此階段不改泵控制、不讓後端直接讀 GPIO，也不回填既有測試 log。`raspberry_pi/control/` 的 session／SQLite 是尚未接到這個實機辨識服務的另一條控制路徑，不用它冒充已部署功能。

## 方案

1. **建議：Pi 完成量測後，寫入本機待送佇列，再由非 GPIO 的背景工作 POST 現有 API。** 網路不會卡住 LCD 或流量計；服務重啟後用同一 `session_id` 補送。需要少量 Pi 端佇列程式與後端校正狀態欄位。
2. Pi 在計量迴圈直接 POST：改動較少，但請求逾時會卡住量測；斷線或 Pi 重啟會遺失資料。
3. 等真泵控制服務完工再由控制 session 寫入：可與泵的停止原因一致，但現有實機辨識／量測功能無法先留下網站紀錄。

## 建議資料流與事件規則

```text
辨識成功 people.id → 保留 face_person_id、固定 session_id 與當時脈波基準
→ 第一個有效脈波記 started_at UTC
→ LCD／journal 持續使用同一 FlowSession 公式顯示估計 mL
→ 最後一個脈波後 20 秒，或人工結束時讀最後脈波
→ 若脈波 > 0 且無流量故障，將固定 JSON 寫入 Pi 本機待送佇列
→ 背景工作 POST 127.0.0.1:3001/api/water-records
→ 後端依 face_person_id 找 users.id，INSERT water_records
→ 個人頁重新整理／自動更新後讀到該筆與統計
```

- payload：`session_id` UUID、`face_person_id`（不是 `users.id`）、`volume_ml`（小數 1 位）、`pulses`（本次脈波差）、`started_at`／`ended_at`（第一／最後有效脈波的 UTC 時間）、`stop_reason`（20 秒靜止為 `completed`，人工提前結束為 `manual`）、`measurement_status = estimated`。後端實機帳號的 `face_person_id` 對應為 1、7、3；由後端決定 `users.id`。
- 辨識完成但沒有脈波：不建立紀錄。流量計故障、脈波倒退、無有效身分：不把不可信 mL 當正常取水寫入；在 journal 保留明確錯誤。校正／清洗模式不計入個人飲水統計。
- 若 Pi 在本次出水尚未結束、待送事件尚未落盤前當機，不能憑不完整脈波推算成正常飲水紀錄；重啟後須記錄「未完成計量」供人工檢查。已落盤的待送事件則必須恢復補送。
- `session_id` 與完整 payload 在首次入佇列後不再改動；201 或相同資料的 200 冪等回覆標記已送達。斷線／逾時／5xx 保留並退避重試；400、401、404、409 保留待人工排查，不無限重送。憑證從 Pi 私有設定讀取，journal 不印 token。
- Pi 的校正係數目前 `4611.666666666667 脈波/L` 且 `calibration_confirmed = false`。後端新增每筆 `measurement_status`，網站明示「估計」，歷史舊資料標成「未標記」；正式校正後新紀錄才改為「已校正」。統計可包含估計值，但摘要要提示這個性質，避免將暫定估算當精確測量。
- 使用者 2026-12-09 改選 20 秒無脈波結束 session；`ended_at` 記最後脈波時間，網站資料通常在停水約 20 秒後出現。網站既有手動重新整理與自動更新可沿用。

## 實作順序（確認方案後才寫程式）

1. **後端資料契約與遷移**：更新 `docs/api-contract.md`、`backend/src/db/schema.sql`、`backend/src/db/index.js`、`backend/src/routes/water-records.js`。既有 SQLite 只會執行 `CREATE TABLE IF NOT EXISTS`，因此新增欄位必須在啟動時安全、冪等地遷移，不能只改 schema.sql。接受並回傳 `measurement_status`；既有紀錄保留，API 的 `session_id` 冪等規則維持。測試新舊 DB、估計／已校正／無效欄位、重送與衝突。
2. **Pi 待送佇列與 HTTP 客戶端**：在 `raspberry_pi/recognition/` 新增單一職責的記錄上傳模組，使用標準庫 SQLite 持久保存完整 payload，以短逾時呼叫 loopback API，背景重試且不碰 GPIO。私有 token／佇列檔不進 Git。測試斷線、重啟、201／200、非重試錯誤和同一 UUID 不重複寫入。
3. **辨識計量生命週期接線**：修改 `raspberry_pi/recognition/live_recognize.py`、`flow_idle.py` 與 unit 設定。辨識交接時固定身分與 UUID；第一／最後脈波記時間，結束前再取一次 counter；完成後先存待送佇列，再清除 session 回待機。HTTP 工作不可阻塞 0.1 秒流量迴圈。保留原有 LCD／journal 顯示，待機時間改為 20 秒。測試無水、單次出水、短暫停流、手動結束、流量故障、Pi 程序重啟。
4. **網站呈現**：`frontend/src/components/dashboard/records-table.jsx` 為估計紀錄加標記；`backend/src/services/stats-service.js` 與儀表板摘要提供「包含估計值」提示。真實帳號的取水明細與統計讀同一筆後端紀錄；`demo` 展示資料仍獨立。測試個人資料隔離及標示。
5. **部署與驗收**：本機用暫存 DB／假 HTTP 執行聚焦測試，確認既有資料遷移不刪除紀錄。備份 Pi 服務檔與後端 DB，再依序部署後端、網站、Pi 程式；先測後端 health、身份對應與無水不寫入。接水前通知使用者，再做一筆實際量杯測試：Pi 最終 mL／脈波、API 回覆、SQLite 唯一 `session_id`、對應帳號網站明細與統計一致。重送同一事件確認筆數不變；斷線測試須確保水泵／量測不受影響。失敗則停用上傳並保留佇列，回復前版程式；資料庫備份只供確認無新寫入後的緊急復原，不能直接覆蓋使用中的新紀錄。

## 已確認決定

1. 只有一般取水上傳；校正／清洗可切換為不上傳，避免測試水量進入個人飲水統計。
2. 最後脈波後 20 秒結束本次出水並送到網站。

