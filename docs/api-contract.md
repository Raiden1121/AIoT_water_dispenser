# 小水滴（WaterDrop AIoT）API 契約規格書

> 本文件定義 Node.js 後端（`backend/`）提供的 **13 支 HTTP REST API 端點**，涵蓋**硬體／韌體夥伴對接規範**、**瀏覽器前端與行動端認證流程**、資料驗證邊界、錯誤代碼以及 Python 呼叫範例。

---

## 1. 共通規範

| 項目 | 說明 |
| --- | --- |
| **Base URL** | 本機開發／樹莓派內部呼叫：`http://127.0.0.1:3001`<br>區網（筆電／手機同 Wi-Fi）：`http://<樹莓派區網IP>:3001` |
| **資料格式** | 全數採用 `application/json; charset=utf-8` |
| **硬體保護認證** | Header 帶入 `X-Device-Token: <與 backend/.env 中 DEVICE_API_TOKEN 相同>`（預設 `waterdrop-local-device-token`） |
| **使用者 Session 認證** | 登入成功後由後端簽發 HMAC-SHA256 `HttpOnly`、`SameSite=Lax` Cookie（名稱：`waterdrop_session`），所有 `/api/me/*` 皆嚴格綁定本人 `req.user.id`，**絕不信任請求內傳入的 `user_id`** |
| **時間與時區** | 資料庫儲存與 API 時間欄位一律為 **ISO-8601 UTC**（例如 `2026-12-08T08:30:00.000Z`）；每日統計、4 時段分類與近 7 天圖表則於後端統一依 **台北時間（`Asia/Taipei`, UTC+8）** 換算 |
| **統一錯誤格式** | `{ "error": "<ERROR_CODE>", "message": "<繁體中文說明>" }` |

### `face_person_id` 與系統帳號對照表

| `face_person_id`（夥伴人臉庫 `people.id`） | 系統帳號 (`username`) | 顯示姓名 | 預設身體數值（可登入後修改） | 資料隔離說明 |
| --- | --- | --- | --- | --- |
| `1` | `rytsai` | 蔡瑞陽 | `174 cm` / `68 kg`（目標 `2,244 mL`） | 僅接收真實飲水機推播 |
| `2` | `cychen` | 陳俊岳 | `176 cm` / `72 kg`（目標 `2,376 mL`） | 僅接收真實飲水機推播 |
| `3` | `jmtsai` | 蔡仁懋 | `171 cm` / `64 kg`（目標 `2,112 mL`） | 僅接收真實飲水機推播 |
| `NULL` | `demo` | 展示範例帳號 | `170 cm` / `65 kg`（目標 `2,145 mL`） | 內建滾動 7 天示範數據，不與硬體混用 |

---

## 2. 給硬體／韌體夥伴（`raspberry_pi/`）的對接端點

軟體組與硬體組**各管各的資料庫**，樹莓派 Python 程式無需直接讀寫 `backend/data/water_app.sqlite3`，只需在以下兩個時間點發送本機 HTTP POST 請求即可：

### 2.1 `POST /api/water-records` — 出水結束推播飲水事件

- **認證**：Header 必須帶 `X-Device-Token`
- **請求 JSON 欄位**：

| 欄位 | 型別 | 必填 | 驗證規則／說明 |
| --- | --- | --- | --- |
| `session_id` | `string` | 是 | 每次取水的唯一識別碼（建議 UUID v4，1–128 字元）。**相同 `session_id` 與相同內容重送會回傳 `200 idempotent: true` 不會重複計量** |
| `face_person_id` | `integer` | 與 `user_id` 擇一 | 夥伴人臉庫對應之 `1` / `2` / `3`（正整數，優先使用此欄） |
| `user_id` | `integer` | 選填 | 僅當不方便帶 `face_person_id` 時使用 |
| `volume_ml` | `number` | 是 | 本次出水量（`0` ～ `10000` mL，後端四捨五入至小數點後 1 位） |
| `pulses` | `integer` | 選填 | YF-S401 流量計累積脈波數（非負整數，預設 `0`） |
| `started_at` | `string` | 是 | 開始出水時間（ISO-8601 UTC） |
| `ended_at` | `string` | 是 | 結束出水時間（ISO-8601 UTC，必須 `>= started_at`） |
| `stop_reason` | `string` | 選填 | 停止原因（最長 64 字元，預設 `'completed'`；建議值：`level_reached` 滿水停泵、`cup_removed` 移杯停止、`timeout` 逾時停泵、`manual` 手動停止、`completed` 正常完成） |

- **回應狀態碼**：
  - `201 Created`：`{ "idempotent": false, "record": { ... } }`
  - `200 OK`：`{ "idempotent": true, "record": { ... } }`（相同 `session_id` 且同使用者／同水量重送）
  - `409 Conflict`（`SESSION_CONFLICT`）：相同 `session_id` 但 `user_id` 或 `volume_ml` 與先前寫入不符
  - `400 Bad Request`（`VALIDATION_ERROR`）：欄位缺失或超出範圍
  - `401 Unauthorized`（`INVALID_DEVICE_TOKEN`）：缺少或錯誤的 `X-Device-Token`
  - `404 Not Found`（`USER_NOT_FOUND`）：找不到對應 `face_person_id` 的組員

- **Python 實作範例（含 `session_id` 冪等防重與逾時保護）**：

```python
import uuid
import requests

API_BASE = "http://127.0.0.1:3001"
DEVICE_TOKEN = "waterdrop-local-device-token"  # 需與 backend/.env 一致

def report_water_dispense(
    face_person_id: int,
    volume_ml: float,
    pulses: int,
    started_at_iso: str,
    ended_at_iso: str,
    stop_reason: str = "level_reached",
    session_id: str | None = None,
) -> dict:
    payload = {
        "session_id": session_id or str(uuid.uuid4()),
        "face_person_id": int(face_person_id),
        "volume_ml": float(volume_ml),
        "pulses": int(pulses),
        "started_at": started_at_iso,
        "ended_at": ended_at_iso,
        "stop_reason": stop_reason,
    }
    resp = requests.post(
        f"{API_BASE}/api/water-records",
        headers={"X-Device-Token": DEVICE_TOKEN},
        json=payload,
        timeout=3,
    )
    resp.raise_for_status()
    return resp.json()
```

---

### 2.2 `POST /api/auth/face-handoff` — 人臉辨識通過之短效登入交接

當樹莓派透過 YuNet + SFace 穩定辨識出某位組員後，可選擇呼叫此 API 建立 **60 秒有效、僅限使用一次** 的登入交接憑證；同區網的筆電或手機只要停留在 `/login` 頁面，就會在 2 秒內自動顯示 **「以 ○○○ 身分一鍵登入」**。

- **認證**：Header 必須帶 `X-Device-Token`
- **請求 JSON**：`{ "face_person_id": 1, "confidence": 0.92 }`（`confidence` 選填，須介於 `0` 至 `1`）
- **回應 `201 Created`**：
  ```json
  {
    "handoff_id": 1,
    "face_person_id": 1,
    "display_name": "蔡瑞陽",
    "expires_at": "2026-12-08T03:55:57.716Z",
    "ttl_seconds": 60
  }
  ```
- **常見錯誤**：`400 VALIDATION_ERROR`、`401 INVALID_DEVICE_TOKEN`、`404 FACE_PERSON_NOT_BOUND`
- **Python 實作範例**：

```python
import requests

def notify_face_handoff(face_person_id: int, confidence: float = 0.92) -> dict:
    resp = requests.post(
        "http://127.0.0.1:3001/api/auth/face-handoff",
        headers={"X-Device-Token": "waterdrop-local-device-token"},
        json={"face_person_id": int(face_person_id), "confidence": float(confidence)},
        timeout=2,
    )
    resp.raise_for_status()
    return resp.json()
```

---

## 3. 系統健康檢查端點

### 3.1 `GET /api/health`（公開）

僅檢查本機 SQLite 連線、環境變數與 `frontend/dist` 建置狀態；**不會呼叫外部 Azure API，也不會洩漏任何密鑰**。

- **回應 `200 OK`（資料庫異常時回傳 `503 Service Unavailable`、`status: "degraded"`）**：
  ```json
  {
    "status": "ok",
    "service": "aiot-water-dispenser-backend",
    "database": "connected",
    "user_count": 4,
    "azure_openai_configured": true,
    "ai_fallback_mode": false,
    "device_token_configured": true,
    "frontend_dist_ready": true,
    "timestamp_utc": "2026-12-08T08:00:00.000Z"
  }
  ```

---

## 4. 帳號認證與臉部交接查詢端點

### 4.1 `POST /api/auth/login`（公開）
- **請求**：`{ "username": "demo", "password": "waterdrop123" }`
- **回應 `200 OK`**：簽發 `Set-Cookie: waterdrop_session=...; HttpOnly; SameSite=Lax` 並回傳 `{ "user": { ... } }`
- **錯誤**：`400 VALIDATION_ERROR`、`401 INVALID_CREDENTIALS`

### 4.2 `POST /api/auth/logout`（公開）
- 清除 `waterdrop_session` Cookie，回傳 `200 { "ok": true }`。

### 4.3 `GET /api/auth/me`（需登入）
- **回應 `200 OK`**：回傳當前登入者公開資料（含自動換算後之 `effective_daily_goal_ml` 與 `goal_source`: `'custom' | 'weight_formula' | 'default'`）。
- **錯誤**：未登入或 Cookie 無效回傳 `401 UNAUTHORIZED`。

### 4.4 `GET /api/auth/face-status`（公開，供 `/login` 每 2 秒輪詢）
- 若有未過期且尚未使用的交接紀錄：
  ```json
  {
    "ready": true,
    "handoff_id": 1,
    "display_name": "蔡瑞陽",
    "expires_at": "2026-12-08T03:55:57.716Z",
    "remaining_seconds": 52
  }
  ```
- 若目前無待領取的交接紀錄：回傳 `200 { "ready": false }`。

### 4.5 `POST /api/auth/face-login`（公開，一次性領取交接）
- **請求**：`{ "handoff_id": 1 }`（`handoff_id` 選填；未傳則嘗試領取最新一筆未過期交接）
- **回應 `200 OK`**：以 `UPDATE ... WHERE consumed_at IS NULL AND expires_at > ?` 原子性標記已領取，簽發 `waterdrop_session` Cookie 並回傳 `{ "user": { ... } }`
- **錯誤**：`409 FACE_HANDOFF_UNAVAILABLE`（已過期或已被領取）、`400 VALIDATION_ERROR`、`404 USER_NOT_FOUND`

---

## 5. 個人身體數值與飲水統計／明細端點（皆需登入，嚴格本人隔離）

### 5.1 `PATCH /api/me/profile`
- **請求**（至少提供其中 1 欄，傳 `null` 可清空該欄位）：
  - `height_cm`：`80` ～ `250`（有限數值或 `null`）
  - `weight_kg`：`20` ～ `250`（有限數值或 `null`）
  - `daily_goal_ml`：`500` ～ `6000` 整數，或 `null`（設為 `null` 時恢復 `round(weight_kg * 33)` 自動換算，未填體重預設 `2000 mL`）
- **回應 `200 OK`**：`{ "user": { ...更新後資料與 effective_daily_goal_ml } }`
- **錯誤**：`400 VALIDATION_ERROR`、`401 UNAUTHORIZED`

### 5.2 `GET /api/me/stats/overview?days=7`
- **Query**：`days`（選填，預設 `7`，範圍 `1` ～ `30` 整數）
- **回應 `200 OK`**：
  ```json
  {
    "timezone": "Asia/Taipei",
    "window_days": 7,
    "today": {
      "date": "2026-12-08",
      "total_ml": 1360,
      "count": 4,
      "goal_ml": 2145,
      "completion_pct": 63,
      "remaining_ml": 785,
      "goal_reached": false
    },
    "weekly": [
      { "date": "2026-12-02", "label": "12/02", "weekday": "三", "total_ml": 2260, "count": 6, "goal_ml": 2145, "goal_reached": true }
    ],
    "time_slots": [
      { "key": "morning", "label": "晨間", "range": "05:00–11:00", "total_ml": 4200, "count": 12, "share_pct": 30 },
      { "key": "afternoon", "label": "午後", "range": "11:00–17:00", "total_ml": 5200, "count": 14, "share_pct": 37 },
      { "key": "evening", "label": "傍晚", "range": "17:00–22:00", "total_ml": 3100, "count": 8, "share_pct": 22 },
      { "key": "night", "label": "夜間", "range": "22:00–05:00", "total_ml": 1680, "count": 4, "share_pct": 11 }
    ],
    "summary_7d": {
      "total_ml": 14180,
      "total_count": 38,
      "avg_daily_ml": 2026,
      "avg_per_dispense_ml": 373,
      "days_met_goal": 4,
      "active_days": 7,
      "dominant_slot": "afternoon"
    }
  }
  ```

### 5.3 `GET /api/me/water-records?limit=20&offset=0`
- **Query**：`limit`（`1` ～ `100`，預設 `20`）、`offset`（`>= 0`，預設 `0`）
- **回應 `200 OK`**：`{ "items": [...], "total": 39, "limit": 8, "offset": 0, "has_more": true }`（依 `started_at DESC, id DESC` 排序，每筆含 `duration_seconds` 與 `stop_reason`）

---

## 6. Azure OpenAI 個人飲水分析與 Guardrail 對話端點（皆需登入）

### 6.1 `POST /api/me/ai/analyze` — MVP 個人飲水診斷
- **請求**：`{ "days": 7 }`（選填，`1` ～ `30`）
- **後端行為**：僅讀取 `req.user` 本人身高、體重、目標與近 `days` 天統計送往 Azure OpenAI；若 `AI_FALLBACK_MODE=false`（預設嚴格模式）且未設定金鑰或連線異常，回傳明確 HTTP 錯誤碼，絕不靜默假冒 AI。
- **回應 `200 OK`**：
  ```json
  {
    "source": "azure_openai",
    "model": "gpt-4.1-mini",
    "fallback_notice": null,
    "generated_at": "2026-12-08T07:40:00.000Z",
    "window_days": 7,
    "context_snapshot": { "display_name": "展示範例帳號", "daily_goal_ml": 2145, "today_total_ml": 1360 },
    "analysis": {
      "headline": "午後補水穩定，晚間再補足即可達標",
      "summary": "...",
      "goal_explanation": "...",
      "hydration_status": "on_track",
      "tips": [
        { "title": "...", "detail": "..." },
        { "title": "...", "detail": "..." },
        { "title": "...", "detail": "..." }
      ]
    }
  }
  ```

### 6.2 `POST /api/me/ai/chat` — 雙層 Guardrail AI 顧問對話
- **請求**：
  ```json
  {
    "message": "依我近 7 天喝水紀錄，哪個時段最需要補水？",
    "history": [
      { "role": "user", "content": "..." },
      { "role": "assistant", "content": "..." }
    ]
  }
  ```
  - `message`：1–1000 字元非空字串。
  - `history`：選填陣列，僅允許 `role` 為 `'user'` 或 `'assistant'`、內容 1–2000 字元，後端自動裁切保留最近 10 則。
- **回應 `200 OK`**：
  ```json
  {
    "source": "azure_openai",
    "model": "gpt-4.1-mini",
    "fallback_notice": null,
    "guardrail_triggered": false,
    "guardrail_reason": null,
    "reply": "...",
    "suggested_followups": ["...", "..."],
    "generated_at": "2026-12-08T07:42:00.000Z"
  }
  ```
  - 若觸發 Guardrail（第一層規則攔截 Prompt Injection／明確無關主題 `source: "guardrail"`，或第二層模型策略攔截 `guardrail_reason: "model_policy"`），`guardrail_triggered` 為 `true` 並禮貌婉拒引導回飲水議題。
- **AI 端點常見錯誤碼**：
  - `503 AI_NOT_CONFIGURED`（嚴格模式下未填入 `.env` Azure 設定）
  - `502 AI_AUTH_ERROR` / `AI_DEPLOYMENT_NOT_FOUND` / `AI_UPSTREAM_ERROR` / `AI_INVALID_RESPONSE`
  - `429 AI_RATE_LIMITED`
  - `504 AI_TIMEOUT`
