# 小水滴（WaterDrop AIoT）軟體實作計畫與分批驗收指南

> 本文件定義「軟體端（React 前端 + Node.js 後端 + Azure OpenAI）」的**系統邊界、資料夾架構、資料庫設計、API 契約**，以及**5 個大 Batch（細拆為 11 個子批次）的逐批交付與驗收標準**。
> 視覺規範以 [`frontend/DESIGN.md`](../frontend/DESIGN.md) 為唯一依據。

---

## 1. 團隊分工與系統解耦架構

本專案採取**軟硬體完全並行、各管各的資料庫、透過本機 HTTP REST API 傳遞事件**的解耦架構：

```mermaid
flowchart LR
    subgraph HW["夥伴負責（保持不動）：raspberry_pi/"]
        PIR[PIR + USB/Pi Camera<br/>YuNet + SFace]
        FDB[(私有人臉 DB<br/>faces_sface.sqlite3)]
        CTRL[感測器與水泵控制<br/>YF-S401 / HC-SR04 / E18]
        PIR --> FDB
        PIR --> CTRL
    end

    subgraph BE["軟體後端（本計畫新建）：backend/ (Node.js)"]
        API[Express REST API<br/>Port 3001]
        DB[(應用資料庫<br/>water_app.sqlite3)]
        AI[Azure OpenAI Service<br/>+ System Prompt Guardrail]
        API <--> DB
        API <--> AI
    end

    subgraph FE["軟體前端（本計畫新建）：frontend/ (React + Vite)"]
        UI[Landing / Login / Dashboard / AI Advisor<br/>Slush Sticker Design System]
    end

    PIR -. "POST /api/auth/face-handoff<br/>(預留人臉辨識通知)" .-> API
    CTRL -. "POST /api/water-records<br/>(出水結束推播 JSON)" .-> API
    UI <--> |"Cookie Session + JSON API<br/>(正式部署由 Node.js serve dist/)"| API
```

### 工作界線（不干擾夥伴原則）
- **完全不動的既有目錄**：`raspberry_pi/`（含 `recognition/`、`control/`、`api/`）、`config/`、`web/`、`tests/`。
- **我們新建與維護的目錄**：
  - `frontend/`：React 19 + Vite + Tailwind v4 + Oxlint (`outtrue`)
  - `backend/`：Node.js + Express + SQLite (`better-sqlite3`) + Azure OpenAI + Mock 測試腳本
  - `docs/software-implementation-plan.md`（本計畫書）與最終於根目錄 `README.md` 補充前後端啟動章節。

---

## 2. 完整資料夾樹狀圖

```text
AIoT_water_dispenser/
├── README.md                              # Batch 5B 補充前後端與樹莓派啟動說明
├── 實作內容及分工.md
├── docs/
│   └── software-implementation-plan.md    # 本文件（分批進度與驗收勾選表）
│
├── frontend/                              # React 19 + Vite + Tailwind v4 + Outtrue
│   ├── DESIGN.md                          # Slush 貼紙風設計系統規範（已對齊小水滴）
│   ├── README.md                          # Batch 5B：前端架構、Design System 與指令說明
│   ├── .oxlintrc.json                     # Oxlint + outtrue 規則設定
│   ├── vite.config.js                     # React + Tailwind v4 + @ alias + /api proxy
│   ├── package.json
│   └── src/
│       ├── index.css                      # Tailwind v4 @theme 色票、字型、圓角與跑馬燈動畫
│       ├── main.jsx
│       ├── App.jsx                        # 路由設定（/, /login, /dashboard, /ai）
│       ├── lib/
│       │   ├── cn.js                      # class 合併工具
│       │   ├── api.js                     # 統一 fetch 封裝（含 cookie 與錯誤處理）
│       │   └── auth-context.jsx           # 全域登入狀態與使用者資料 Context
│       ├── components/
│       │   ├── ui/                        # Outtrue 納管基礎元件（Primitives）
│       │   │   ├── button.jsx
│       │   │   ├── card.jsx
│       │   │   ├── badge.jsx
│       │   │   ├── input.jsx
│       │   │   └── dialog.jsx
│       │   ├── layout/
│       │   │   ├── marquee.jsx            # 頂部純黑滾動跑馬燈
│       │   │   ├── navbar.jsx             # 膠囊導覽列 + 小水滴 Logo Mark
│       │   │   └── app-shell.jsx          # 共用外框
│       │   ├── brand/
│       │   │   ├── water-drop-logo.jsx    # 小水滴 SVG Logo
│       │   │   ├── ribbon-graphic.jsx     # 藍色立體感緞帶 SVG 裝飾
│       │   │   └── sticker-icons.jsx      # SDGs 3/6/12、水滴、AI 貼紙 SVG
│       │   ├── dashboard/
│       │   │   ├── profile-modal.jsx      # 身高/體重/每日目標設定視窗
│       │   │   ├── daily-progress-card.jsx# 今日進度與達成率環形圖
│       │   │   ├── weekly-trend-chart.jsx # 近 7 天趨勢圖 + 目標基準虛線
│       │   │   ├── time-slot-chart.jsx    # 一日補水時段分佈圖（早/午/晚/夜）
│       │   │   └── records-table.jsx      # 近期取水明細列表與分頁
│       │   └── ai/
│       │       ├── analysis-card.jsx      # MVP：個人飲水文字分析與改善建議卡
│       │       └── chat-panel.jsx         # 進階：帶 Guardrail 的 AI 互動聊天室
│       ├── pages/
│           ├── landing-page.jsx           # 首頁：小水滴理念 + 運作流程 + SDGs
│           ├── login-page.jsx             # 登入頁：帳密登入 + 臉部辨識登入預留區
│           ├── dashboard-page.jsx         # 個人飲水分析儀表板
│           ├── ai-advisor-page.jsx        # AI 飲水顧問頁
│           └── status-page.jsx            # 系統與 API Health 狀態檢查頁（/status）
│       └── __tests__/                     # 每批次對應之前端 Vitest + Testing Library 測試
│
├── backend/                               # Node.js 輕量後端（ARM64 樹莓派 5 相容）
│   ├── README.md                          # Batch 2A 建立：給第一次閱讀者看懂架構、DB、API 與對接方式
│   ├── .env.example                       # 環境變數範本（不含真實金鑰）
│   ├── package.json                       # express, better-sqlite3, bcryptjs, cookie-parser, dotenv, openai
│   ├── data/                              # （gitignore）本機 SQLite 檔案 water_app.sqlite3
│   ├── scripts/
│   │   ├── seed.js                        # 建立三位組員預設帳號與測試資料
│   │   ├── mock-hardware-push.js          # 模擬樹莓派打 POST /api/water-records 與 face-handoff
│   │   └── verify-backend.mjs             # 自動化驗收測試腳本（認證/隔離/統計/冪等）
│   └── src/
│       ├── config.js                      # 集中讀取與驗證 .env 設定
│       ├── server.js                      # Express 入口（API + 靜態託管 frontend/dist）
│       ├── db/
│       │   ├── index.js                   # SQLite 連線管理（WAL 模式、外鍵啟用）
│       │   └── schema.sql                 # users, water_records, face_handoffs
│       ├── middleware/
│       │   ├── auth.js                    # HMAC HttpOnly Cookie 驗證與使用者載入
│       │   └── device-auth.js             # 硬體推播 X-Device-Token 驗證
│       ├── routes/
│       │   ├── health.js                  # GET /api/health
│       │   ├── auth.js                    # login, logout, me, face-handoff, face-status, face-login
│       │   ├── profile.js                 # PATCH /api/me/profile
│       │   ├── water-records.js           # POST /api/water-records, GET /api/me/water-records
│       │   ├── stats.js                   # GET /api/me/stats/overview
│       │   └── ai.js                      # POST /api/me/ai/analyze, POST /api/me/ai/chat
│       └── services/
│           ├── stats-service.js           # Asia/Taipei 每日目標、近 7 天趨勢與 4 時段統計
│           └── azure-openai-service.js    # Azure OpenAI 串接 + 嚴格 Guardrail + 可選離線模式
│
├── raspberry_pi/                          # 【夥伴負責，不動】
├── config/                                # 【不動】
├── web/                                   # 【既有舊版，不動】
└── tests/                                 # 【既有測試，不動】
```

---

## 3. SQLite 資料庫設計（`backend/data/water_app.sqlite3`）

### `users`（三位真人組員 + 一位展示範例帳號，含個人身體數值）

> **雙軌帳號策略（展示與實機徹底分離）**：
> - **三位真人組員**（`rytsai` 蔡瑞陽、`cychen` 陳俊岳、`jmtsai` 蔡仁懋）：嚴格綁定 `face_person_id = 1, 2, 3`，預設 **0 筆模擬飲水紀錄**，僅接收來自樹莓派硬體辨識後的真實取水事件（或顯式手動模擬推送）。
> - **一位展示範例帳號**（`demo` 展示範例帳號）：`face_person_id = NULL`（永遠不會與硬體人臉辨識碰撞），後端啟動或執行 `npm run seed` 時會自動以冪等 `session_id = demo-seed-...` 補齊滾動近 7 天擬真飲水數據（含達標／未達標日、早午晚夜四時段與多種停止原因），確保展示時儀表板圖表永遠美觀完整，同時不污染三位真人組員的真實資料庫紀錄。

| 欄位 | 型別 | 說明 |
| --- | --- | --- |
| `id` | `INTEGER PRIMARY KEY` | 系統內部使用者 ID |
| `username` | `TEXT UNIQUE NOT NULL` | 登入帳號（真人組員 `rytsai`, `cychen`, `jmtsai`；展示帳號 `demo`） |
| `display_name` | `TEXT NOT NULL` | 顯示姓名（蔡瑞陽、陳俊岳、蔡仁懋、展示範例帳號） |
| `password_hash` | `TEXT NOT NULL` | bcrypt 雜湊密碼 |
| `face_person_id` | `INTEGER UNIQUE` | 對應夥伴人臉庫 `people.id`（真人組員為 `1`, `2`, `3`；`demo` 固定為 `NULL`） |
| `height_cm` | `REAL` | 身高（公分，登入後可修改） |
| `weight_kg` | `REAL` | 體重（公斤，登入後可修改） |
| `daily_goal_ml` | `INTEGER` | 自訂每日目標 mL；若為 `NULL` 則自動採 `round(weight_kg * 33)`，未填體重預設 `2000` |
| `created_at` / `updated_at` | `TEXT NOT NULL` | ISO-8601 UTC 時間戳 |

### `water_records`（單次取水紀錄）
| 欄位 | 型別 | 說明 |
| --- | --- | --- |
| `id` | `INTEGER PRIMARY KEY` | 紀錄流水號 |
| `session_id` | `TEXT UNIQUE NOT NULL` | 冪等識別碼（UUID）；同一個 ID 重送不會重複寫入 |
| `user_id` | `INTEGER NOT NULL FK` | 關聯 `users(id)` |
| `volume_ml` | `REAL NOT NULL` | 單次取水量（mL，`>= 0`） |
| `pulses` | `INTEGER NOT NULL DEFAULT 0` | YF-S401 原始脈波數（選填，供硬體除錯） |
| `started_at` | `TEXT NOT NULL` | 開始出水時間（ISO-8601 UTC） |
| `ended_at` | `TEXT NOT NULL` | 結束出水時間（ISO-8601 UTC） |
| `stop_reason` | `TEXT NOT NULL DEFAULT 'completed'` | 停止原因（`level_reached` / `cup_removed` / `timeout` / `manual`） |
| `created_at` | `TEXT NOT NULL` | 寫入資料庫時間 |

### `face_handoffs`（預留：臉部辨識通過之短效交接表）
| 欄位 | 型別 | 說明 |
| --- | --- | --- |
| `id` | `INTEGER PRIMARY KEY` | 流水號 |
| `user_id` | `INTEGER NOT NULL FK` | 辨識對應到的使用者 |
| `face_person_id` | `INTEGER NOT NULL` | 夥伴回傳的 `people.id` |
| `confidence` | `REAL` | 辨識信心值（選填） |
| `created_at` | `TEXT NOT NULL` | 辨識完成時間 |
| `expires_at` | `TEXT NOT NULL` | 過期時間（預設 60 秒內有效） |
| `consumed_at` | `TEXT` | 已被前端領取登入的時間（一次性使用） |

---

## 4. API 端點契約總表

| 分類 | Method & Path | 權限 | 核心輸入／輸出 |
| --- | --- | --- | --- |
| 系統 | `GET /api/health` | 公開 | 回傳服務狀態、DB 連線狀態、Azure OpenAI 是否已設定（不洩漏 Key） |
| 認證 | `POST /api/auth/login` | 公開 | `{ username, password }` → 簽發 `HttpOnly` Cookie 並回傳使用者資料 |
| 認證 | `POST /api/auth/logout` | 登入者 | 清除 Session Cookie |
| 認證 | `GET /api/auth/me` | 登入者 | 回傳當前使用者基本資料、身高體重與計算後之 `effective_daily_goal_ml` |
| 臉部預留 | `POST /api/auth/face-handoff` | `X-Device-Token` | 夥伴韌體傳 `{ face_person_id, confidence? }` → 建立 60 秒有效交接紀錄 |
| 臉部預留 | `GET /api/auth/face-status` | 公開（本機區網） | 查詢飲水機近 60 秒內是否有剛辨識完成待登入的使用者（僅回傳姓名與倒數秒數） |
| 臉部預留 | `POST /api/auth/face-login` | 公開（一次性交接） | 使用未過期交接紀錄簽發 Session Cookie 並標記 `consumed_at` |
| 個人設定 | `PATCH /api/me/profile` | 登入者（本人） | `{ height_cm, weight_kg, daily_goal_ml }` → 更新本人身體數值並回傳更新後資料 |
| 硬體寫入 | `POST /api/water-records` | `X-Device-Token` | `{ session_id, face_person_id, volume_ml, pulses?, started_at, ended_at, stop_reason? }` → 冪等寫入 |
| 數據統計 | `GET /api/me/stats/overview` | 登入者（本人） | 回傳 `today`（總量、次數、目標、達成率）、`weekly`（近 7 天陣列）、`time_slots`（早/午/晚/夜）、`averages` |
| 歷史明細 | `GET /api/me/water-records` | 登入者（本人） | Query `limit`, `offset` → 分頁回傳本人取水明細（嚴格隔離） |
| AI MVP | `POST /api/me/ai/analyze` | 登入者（本人） | 後端自動彙整本人身高體重＋近 7 天數據送 Azure OpenAI → 回傳個人化文字診斷與改善建議 |
| AI 進階 | `POST /api/me/ai/chat` | 登入者（本人） | `{ message, history[] }` → 結合個人飲水上下文＋嚴格 Guardrail 回應飲水與專案問題 |

---

## 5. 三層級測試與驗收架構（對齊 Exchangent 標準）

參考 `python-6-Exchangent` 的三層測試規範，本專案每一批次交付皆依下列三層標準把關：

1. **第一層：自動化回歸測試（核心主力，完全不呼叫真實 Azure）**
   - **後端（`backend/tests/`）**：使用**暫存隔離 SQLite** + **動態合成飲水事件 Fixtures**（測試極端水量、跨日台北時區、非法身高體重邊界、`session_id` 重送冪等、60 秒臉部交接過期／單次領取）+ **Azure OpenAI Fake/Stub 替身**（不消耗額度、離線可跑，驗證 Prompt 組裝、跨組員資料隔離與 Guardrail 攔截邏輯）。
   - **前端（`frontend/src/__tests__/`）**：使用 `Vitest + React Testing Library + user-event + jsdom` 搭配固定模擬 API 回應，覆蓋元件變體、首頁、`/status` 健康檢查（連線與離線態）、登入與臉部交接、身體數值表單、儀表板圖表與 AI 互動，並通過 `npm run lint`（Oxlint + Outtrue）與 `npm run build`。
2. **第二層：隔離環境瀏覽器畫面與互動檢查（固定種子資料）**
   - 以隔離 SQLite + 固定 7 天模擬飲水資料啟動服務，實測桌機（`1440px` / `1280×720`）與手機（`390px`）RWD 排版、對話框鍵盤 `Tab` / `Enter` / `Escape` 操作與跨路由重新整理。
3. **第三層：真實 Azure OpenAI 與硬體推播人工端到端驗收（獨立記錄）**
   - 填入真實 `.env` 金鑰後，實測真實 Azure OpenAI 個人飲水分析、多輪問答、無關話題（如寫作業、股票）Guardrail 禮貌婉拒，以及執行 `mock-hardware-push.js` 即時寫入並刷新前端圖表。

---

## 6. 五大 Batch（細拆 11 子批次）實作與驗收流程

> **協作原則**：每完成一個子批次（如 `1A`），我們會執行該批次的自動化檢查（`lint` / `build` / API 測試），並向你報告變動檔案與驗收方式；等你確認品質滿意，再進入下一個子批次。

### Batch 1 — 前端 Design System 與「小水滴」公開首頁

- [x] **Batch 1A：Design System 基礎層、字型與 Outtrue 整合**
  - **工作內容**：
    1. 安裝前端所需輕量套件：`react-router-dom`、`lucide-react`、`@fontsource/bowlby-one`、`@fontsource/inter`、`@fontsource/noto-sans-tc`（讓字型離線打包，樹莓派無外網也顯示完美），以及比照 Exchangent 之測試套件：`vitest`、`jsdom`、`@testing-library/react`、`@testing-library/jest-dom`、`@testing-library/user-event`。
    2. 撰寫 `frontend/src/index.css`（導入字型與 `DESIGN.md` 完整 `@theme` 色票、圓角與 marquee 動畫），更新 `frontend/.oxlintrc.json` 將 `known-tokens` 指向 `src/index.css`，並設定 `vitest` 測試環境與 `npm test` 指令。
    3. 建立 `frontend/src/lib/cn.js` 與 `frontend/src/components/ui/` 五大基礎元件（`button.jsx`, `card.jsx`, `badge.jsx`, `input.jsx`, `dialog.jsx`），嚴格符合 `1px solid #000000` 黑框、無陰影無漸層、高圓角規範。
    4. 撰寫對應單元與元件測試（`cn` 工具與五大 UI 基礎元件之變體、無障礙屬性、互動與鍵盤關閉行為）。
  - **驗收標準**：`cd frontend && npm run lint` 0 errors 0 warnings；`npm test` 全部通過；`npm run build` 通過。

- [x] **Batch 1B：全域導覽列、Marquee 跑馬燈與「小水滴 × SDGs」首頁**
  - **工作內容**：
    1. 建立 `brand/`（小水滴 SVG Logo、藍色立體感緞帶 SVG、SDGs 3/6/12 與補水貼紙 SVG）與 `layout/`（全寬純黑跑馬燈 `Marquee`、膠囊 `Navbar`）。
    2. 建立 `LandingPage` 三段全寬色帶：
       - **Band 1（`#dceeff` Sky Wash）**：雕塑感大標題 + 藍色緞帶 + 漂浮水滴/SDGs 貼紙 + 標語 + 雙膠囊按鈕（進入我的儀表板 / 探索專案理念）。
       - **Band 2（`#ffffff` Paper White）**：小水滴專案理念 & 智慧飲水機 4 步驟運作卡片（PIR 喚醒 → 人臉辨識 → 安全定量出水 → 雲端數據與 AI 建議）。
       - **Band 3（`#cccccc` Concrete Gray）**：SDGs 3（健康與福祉）、SDG 6（淨水及衛生）、SDG 12（責任消費與自備杯減塑）貼紙拼貼介紹區 + 頁尾。
    3. 於 `App.jsx` 掛上 React Router 骨架（`/` 首頁、`/status` 系統健康檢查頁與預留 `/login`, `/dashboard`, `/ai` 佔位頁），並先完成精簡版 `/status` 頁面（呼叫 `GET /api/health` 呈現後端連線、SQLite 與 Azure 設定狀態，後端尚未啟動時友善顯示離線）。
    4. 補齊首頁與 `/status` 頁面之 Vitest + Testing Library 元件測試。
  - **驗收標準**：啟動 `npm run dev` 在瀏覽器實際檢視桌機（1440px）與手機（390px）畫面，確認風格對齊 `DESIGN.md`、`npm run lint`、`npm test` 與 `npm run build` 全過。

---

### Batch 2 — Node.js 後端架構、SQLite、認證與硬體 Mock

- [x] **Batch 2A：建立 `backend/` 骨架、SQLite Schema、種子資料與 `backend/README.md`**
  - **工作內容**：
    1. 初始化 `backend/package.json`（ESM 模組、純 JS + Node.js 內建 `node:sqlite` 免 C++ 編譯，Windows 與 ARM64 樹莓派 5 皆零編譯依賴；搭配 `express`, `bcryptjs`, `cookie-parser`, `dotenv`, `cors`, `openai`, `vitest`）。
    2. 建立 `schema.sql`、`db/index.js`（開啟 WAL 與 foreign_keys）、`scripts/seed.js`（建立蔡瑞陽、陳俊岳、蔡仁懋三位組員初始帳號與預設身體數值）、`.env.example`、`GET /api/health`。
    3. 撰寫 **`backend/README.md`**，給第一次閱讀專案的人清楚說明後端目錄、資料表結構、環境變數、啟動方式與夥伴硬體對接方法。
  - **驗收標準**：執行 `npm run seed` 建立 SQLite 並啟動 server，`GET /api/health` 回傳 200 且三位組員資料正確存在。

- [x] **Batch 2B：帳號認證、本人權限隔離、個人數值與臉部辨識預留接口**
  - **工作內容**：
    1. 實作 HMAC-SHA256 簽章 `HttpOnly` + `SameSite=Lax` Cookie Session 與 `requireAuth` middleware。
    2. 實作 `POST /api/auth/login`、`POST /api/auth/logout`、`GET /api/auth/me`、`PATCH /api/me/profile`（驗證身高 80–250 cm、體重 20–250 kg、目標 500–6000 mL）。
    3. 實作臉部辨識交接預留接口：`POST /api/auth/face-handoff`、`GET /api/auth/face-status`、`POST /api/auth/face-login`。
  - **驗收標準**：執行自動化腳本驗證登入、Cookie 保護、登出、跨帳號隔離（A 無法讀寫 B）、更新身高體重與臉部辨識交接一次性使用。

- [x] **Batch 2C：硬體推播端點、統計聚合 API 與 Mock 模擬腳本**
  - **工作內容**：
    1. 實作 `POST /api/water-records`（驗證 `X-Device-Token`、由 `face_person_id` 反查 `user_id`、`session_id` 冪等防重）。
    2. 實作 `stats-service.js` 與 `GET /api/me/stats/overview`（依 `Asia/Taipei` 計算今日總量/次數/達成率、近 7 天每日數據、早/午/晚/夜 4 時段分佈）及 `GET /api/me/water-records` 分頁查詢。
    3. 撰寫 `backend/scripts/mock-hardware-push.js`（支援 `--seed-7days` 產生三位組員 7 天擬真飲水紀錄，與 `--single` 模擬單次即時出水與人臉交接）及 `verify-backend.mjs` 完整回歸測試。
  - **驗收標準**：`verify-backend.mjs` 全數通過，確認重複 `session_id` 不重複計算、時區跨日計算正確、不同組員統計完全隔離。

---

### Batch 3 — 前端登入、身體數值設定與飲水視覺化儀表板

- [x] **Batch 3A：前端 API 層、登入頁與個人身體數值設定**
  - **工作內容**：
    1. 於 `frontend/vite.config.js` 加入 `/api` proxy 至 `http://localhost:3001`；建立 `src/lib/api.js` 與 `src/lib/auth-context.jsx`（保護路由：未登入進 `/dashboard` 或 `/ai` 自動導向 `/login`）。
    2. 製作 `LoginPage`：帳密登入表單、三位組員測試帳號說明卡（開發便利性）、以及「飲水機臉部辨識感應登入」卡片（輪詢 `GET /api/auth/face-status`，當偵測到夥伴剛辨識完成時顯示一鍵登入按鈕）。
    3. 製作 `ProfileModal`（個人身體數值設定：身高、體重、即時預覽建議飲水量 `體重 × 33 mL`、可改自訂目標並儲存）。
  - **驗收標準**：前段能正常登入／登出、重整頁面維持登入、修改身高體重後重新整理仍保留、且可用 `mock-hardware-push.js --face 1` 實測臉部交接一鍵登入！

- [x] **Batch 3B：個人飲水量數據視覺化儀表板**
  - **工作內容**：
    1. 安裝 `recharts` 製作符合 `DESIGN.md` 風格（黑框卡片、無陰影、六色貼紙色盤、`tabular-nums`）的 4 大資料模組：
       - `DailyProgressCard`（今日總取水量 mL / 目標 mL / 環形達成率 / 今日次數）
       - `WeeklyTrendChart`（近 7 天每日取水量柱狀圖 + 個人目標基準虛線）
       - `TimeSlotChart`（晨間 / 午後 / 傍晚 / 夜間飲水時段佔比圖）
       - `RecordsTable`（近期取水明細：時間、mL、耗時、停止原因中文徽章與分頁載入）
    2. 加上無資料空狀態畫面與手動重新整理按鈕。
  - **驗收標準**：三位組員各自登入看到完全不同的個人圖表；跑一次 `mock-hardware-push.js --single` 推送一筆新喝水事件，點刷新即可看到數字、環圖與明細即時更新；`npm run lint` 與 `npm run build` 0 errors。

---

### Batch 4 — Azure OpenAI 串接與 Guardrail

- [x] **Batch 4A：後端 Azure OpenAI Service、MVP 分析 API 與 Guardrail 聊天 API**
  - **工作內容**：
    1. 建立 `backend/src/services/azure-openai-service.js`（從 `.env` 讀取 `AZURE_OPENAI_ENDPOINT`, `AZURE_OPENAI_API_KEY`, `AZURE_OPENAI_DEPLOYMENT`, `AZURE_OPENAI_API_VERSION`）。
    2. **嚴格模式預設開啟（`AI_FALLBACK_MODE=false`）**：未填 Key 或連線失敗時回傳明確錯誤原因，絕不靜默假冒 AI；僅在手動設定 `AI_FALLBACK_MODE=true` 時才回傳明確標記「離線規則摘要」的備援回應。
    3. 實作 `POST /api/me/ai/analyze`（MVP）：自動注入該使用者身高、體重、每日目標與近 7 天統計，輸出結構化分析（現況摘要、建議目標解說、3 條個人改善建議）。
    4. 實作 `POST /api/me/ai/chat`（進階）：透過嚴格 System Prompt Guardrail，僅回答「小水滴專案、飲水數據、補水與健康喝水」相關提問；無關話題（程式作業、投資、政治、閒聊等）一律禮貌婉拒並引導回飲水議題。
  - **驗收標準**：以真實 Azure Key 測試分析與聊天 API，並驗證至少 3 題無關問題皆被 Guardrail 成功攔截拒絕。

- [x] **Batch 4B：前端個人飲水 AI 分析卡（MVP）與 AI 顧問聊天室（進階）**
  - **工作內容**：
    1. 在儀表板與 `/ai` 頁面整合 **MVP 個人飲水文字分析報告卡**（一鍵呼叫 `/api/me/ai/analyze`、清晰排版呈現分析摘要與行動建議，支援載入與錯誤重試狀態）。
    2. 建立 **小水滴 AI 顧問聊天介面**（快捷問題膠囊按鈕、對話氣泡區、輸入送出、清晰顯示 Guardrail 提醒與服務狀態）。
  - **驗收標準**：端到端實測 AI 分析與多輪聊天、驗證無關問題拒絕體驗、`npm run lint` 與 `npm run build` 0 errors。

---

### Batch 5 — 樹莓派 5 整合部署與完整文件交付

- [x] **Batch 5A：單一服務靜態託管與 Raspberry Pi 5 (ARM64) 部署驗證**
  - **工作內容**：
    1. 於 `backend/src/server.js` 完成生產模式靜態託管 `../frontend/dist` 與 React Router SPA fallback。
    2. 檢查所有套件之 ARM64 樹莓派 5 相容性與無外部 CDN 依賴，新增一鍵 build + 啟動腳本。
  - **驗收標準**：打包 `frontend` 後僅啟動單一 `node src/server.js`，完整走通「首頁 → 登入 → 身體設定 → 圖表 → Mock 推水 → AI 分析與聊天」且重新整理任何子路由皆不 404。

- [x] **Batch 5B：文件補齊與團隊交接指南**
  - **工作內容**：
    1. 撰寫 `frontend/README.md`，複查並完善 `backend/README.md`（含給夥伴的 Python 呼叫 `POST /api/water-records` 5 行程式碼範例）。
    2. 在根目錄 `README.md` 補充「軟體前後端（React + Node.js）開發與樹莓派啟動方式」章節（保留原本團隊硬體與現況內容不刪改）。
  - **驗收標準**：組員第一次閱讀即可照 README 順利完成環境安裝、假資料模擬與前後端啟動。
