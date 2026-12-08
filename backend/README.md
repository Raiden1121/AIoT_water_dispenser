# 小水滴（WaterDrop AIoT）Node.js 後端說明文件

本目錄為「小水滴」智慧飲水機的 **Web 軟體後端（Node.js + Express 5 + `node:sqlite` + Azure OpenAI）**，專為 **Windows 開發筆電** 與 **Raspberry Pi 5（8GB RAM, ARM64 Linux）** 輕量部署設計。

> 完整 13 支 API 的欄位型別、錯誤代碼與 Python 範例請見 [`../docs/api-contract.md`](../docs/api-contract.md)。

---

## 1. 系統角色與團隊解耦原則

為了讓硬體組與軟體組完全並行開發、互不覆寫檔案：
- **夥伴維護的目錄（軟體組絕對不動）**：`raspberry_pi/`、`config/`、`web/`、`tests/`。
- **軟體後端 `backend/`**：獨立維護應用資料庫 `backend/data/water_app.sqlite3`，提供：
  1. **雙軌帳號隔離認證**：`rytsai / cychen / jmtsai` 三位真人組員僅接收真實飲水機推播；`demo` 展示帳號獨立呈現近 7 天示範數據。
  2. **硬體事件接收端點**：`POST /api/water-records`（`session_id` 冪等防重）與 `POST /api/auth/face-handoff`（60 秒一次性臉部交接）。
  3. **統計聚合服務**：依 **台北時間（`Asia/Taipei`）** 計算今日達成率、近 7 天趨勢與早／午／晚／夜 4 時段佔比。
  4. **Azure OpenAI 整合與雙層 Guardrail**：在後端安全保管金鑰，實作 MVP 個人飲水分析與嚴格 Guardrail 問答。
  5. **單一服務靜態託管**：生產模式自動託管 `../frontend/dist` 與 React Router SPA fallback，讓樹莓派只需跑一個 Node.js 程序。

> **零編譯門檻**：資料庫直接採用 Node.js 22.13+ 內建的 `node:sqlite` 搭配純 JS `bcryptjs`，在 Windows 與樹莓派 ARM64 上皆不需要 `node-gyp` 或 C++ 編譯工具。

---

## 2. 目錄結構導覽

```text
backend/
├── README.md                            # 本說明文件
├── .env.example                         # 環境變數範本（複製為 .env 使用）
├── package.json                         # npm scripts 與套件清單
├── data/                                # （不進 Git）自動建立之 water_app.sqlite3
├── scripts/
│   ├── seed.js                          # 冪等初始化帳號與 demo 7 天示範數據
│   ├── mock-hardware-push.js            # 模擬樹莓派推送飲水事件、7 天測試資料與臉部交接
│   ├── clean-mock-members.js            # 清除 mock-7d-% 假資料（保留 demo 與真實紀錄）
│   └── start-single-service.js          # 一鍵打包 frontend/dist 並以單一服務啟動（npm run start:single / deploy:single）
├── src/
│   ├── config.js                        # 集中讀取 .env（PORT, DB_PATH, Azure, SERVE_FRONTEND 等）
│   ├── app.js                           # Express 5 應用工廠（API + 靜態託管 frontend/dist + SPA fallback）
│   ├── server.js                        # 啟動入口、自動印出區網 IP 與優雅關閉
│   ├── db/
│   │   ├── schema.sql                   # users / water_records / face_handoffs 資料表
│   │   ├── index.js                     # node:sqlite 連線（WAL 模式、外鍵啟用）
│   │   └── seed-data.js                 # 三位組員 + demo 帳號與目標計算公式
│   ├── middleware/
│   │   ├── auth.js                      # HMAC-SHA256 HttpOnly Cookie 驗證
│   │   └── device-auth.js               # X-Device-Token 硬體保護驗證
│   ├── routes/
│   │   ├── health.js                    # GET /api/health
│   │   ├── auth.js                      # login, logout, me, face-handoff, face-status, face-login
│   │   ├── profile.js                   # PATCH /api/me/profile
│   │   ├── water-records.js             # POST /api/water-records, GET /api/me/water-records
│   │   ├── stats.js                     # GET /api/me/stats/overview
│   │   └── ai.js                        # POST /api/me/ai/analyze, POST /api/me/ai/chat
│   └── services/
│       ├── stats-service.js             # Asia/Taipei 每日統計與 4 時段佔比
│       └── azure-openai-service.js      # Azure OpenAI 串接、雙層 Guardrail 與離線規則備援
└── tests/                               # 7 個 Vitest 回歸測試（:memory: DB + Fake AI，共 27 項測試）
    ├── helpers/http-test-client.js      # In-process HTTP 測試工具
    ├── db-and-seed.test.js
    ├── health.test.js
    ├── auth-and-profile.test.js
    ├── face-handoff.test.js
    ├── water-records-and-stats.test.js
    ├── ai.test.js
    └── spa-hosting.test.js
```

---

## 3. 全新下載專案者：從零建置教學（Windows / Raspberry Pi 5）

如果您是第一次將此 Repository 下載到新電腦或新的 Raspberry Pi 5，請依以下 4 個步驟完成基本環境與資料建置：

### Step 1：確認 Node.js 版本（必須 `>= 22.13`）

```bash
node -v
# 需輸出 v22.13.0 或以上（例如 v22.x / v24.x / v26.x）
```
- Windows 請至 [nodejs.org](https://nodejs.org/) 安裝 Current/LTS 22+；Raspberry Pi OS 可使用 `nvm` 或 NodeSource 安裝 Node.js 22+ ARM64。

### Step 2：安裝前後端相依套件

```bash
cd backend
npm install

cd ../frontend
npm install
```

### Step 3：建立 `backend/.env` 設定檔

複製範本為實際設定檔（`.gitignore` 已忽略 `backend/.env`，不會誤傳到 GitHub）：

- **macOS / Linux / Raspberry Pi**：`cp backend/.env.example backend/.env`
- **Windows PowerShell**：`Copy-Item backend\.env.example backend\.env`

接著打開 `backend/.env` 依需要填入以下欄位：

| 變數名稱 | 預設值／範例 | 說明 |
| --- | --- | --- |
| `PORT` / `HOST` | `3001` / `0.0.0.0` | `0.0.0.0` 讓同一 Wi-Fi 的手機與筆電都能連入 |
| `DB_PATH` | `./data/water_app.sqlite3` | 本機 SQLite 檔案路徑（啟動時自動建檔） |
| `SESSION_SECRET` | （自行填 32+ 字元隨機字串） | Cookie HMAC 簽章密鑰；正式展示建議更換為隨機字串 |
| `DEVICE_API_TOKEN` | `waterdrop-local-device-token` | 樹莓派硬體呼叫 API 需帶的 `X-Device-Token` |
| `FACE_HANDOFF_TTL_SECONDS` | `60` | 臉部辨識交接有效秒數 |
| `AZURE_OPENAI_ENDPOINT` | `https://<resource>.openai.azure.com/` | Azure OpenAI 資源端點 |
| `AZURE_OPENAI_API_KEY` | `<your-api-key>` | Azure Portal「Keys and Endpoint」的 KEY |
| `AZURE_OPENAI_DEPLOYMENT` | `gpt-4.1-mini` | 在 Azure AI Foundry 部署的模型名稱 |
| `AZURE_OPENAI_API_VERSION` | `2024-10-21` | Azure OpenAI API 版本 |
| `AI_FALLBACK_MODE` | `false` | **嚴格模式預設 `false`**；若暫無 Azure 金鑰想先純離線試玩整個介面，可暫時改為 `true` |
| `SERVE_FRONTEND` | `true` | 存在 `../frontend/dist` 時是否由後端一併託管網頁 |

> **如何申請 Azure OpenAI 金鑰**：登入 Azure Portal → 建立「Azure OpenAI」資源 → 進入「Keys and Endpoint」複製 Endpoint 與 KEY 1 → 前往 Azure AI Foundry「Deployments」部署 `gpt-4.1-mini` 或 `gpt-4o-mini` 並將部署名稱填入 `AZURE_OPENAI_DEPLOYMENT`。

### Step 4：初始化 SQLite 基本資料與預設帳號

```bash
cd backend
npm run seed
```

此指令是**冪等的**（重複執行不會覆蓋你已修改的密碼或身高體重），會自動建立 `backend/data/water_app.sqlite3` 與以下 4 組帳號（開發預設密碼皆為 `waterdrop123`）：

| `face_person_id` | 登入帳號 (`username`) | 顯示姓名 | 預設身高 / 體重（目標） | 數據來源與用途 |
| --- | --- | --- | --- | --- |
| `NULL` | `demo` | 展示範例帳號 | `170 cm` / `65 kg`（`2,145 mL`） | **內建滾動近 7 天示範數據**（不與硬體碰撞，專供展示視覺化與 AI） |
| `1` | `rytsai` | 蔡瑞陽 | `174 cm` / `68 kg`（`2,244 mL`） | 真實飲水機推播（初始 0 筆） |
| `2` | `cychen` | 陳俊岳 | `176 cm` / `72 kg`（`2,376 mL`） | 真實飲水機推播（初始 0 筆） |
| `3` | `jmtsai` | 蔡仁懋 | `171 cm` / `64 kg`（`2,112 mL`） | 真實飲水機推播（初始 0 筆） |

---

## 4. 常用啟動、Mock 模擬與測試指令

### 4.1 啟動服務（兩種模式）

| 模式 | 指令（於 `backend/` 執行） | 適用情境 | 瀏覽器開啟網址 |
| --- | --- | --- | --- |
| **單一服務正式／Pi 模式（推薦）** | `npm run deploy:single` | 只需開一個終端機：重新打包前端並由 Node.js 同時提供網站與 API | `http://localhost:3001`<br>或同 Wi-Fi `http://<IP>:3001` |
| **快速單一服務啟動** | `npm run start:single` | 前端已打包過，直接啟動（若尚未打包會自動先 build） | `http://localhost:3001` |
| **純後端開發模式** | `npm run dev` | 搭配另一個終端機 `cd frontend && npm run dev` 熱更新開發（5173 → 3001） | `http://localhost:5173` |

### 4.2 模擬樹莓派硬體事件（請於後端啟動後執行）

```bash
cd backend

# 模擬飲水機即時出水 250 mL 給蔡瑞陽（face_person_id=1）
npm run mock:dispense

# 自訂對象與水量（例如：幫陳俊岳 face=2 倒水 380 mL）
node scripts/mock-hardware-push.js --single --face 2 --ml 380

# 模擬飲水機剛完成人臉辨識，建立 60 秒一次性登入交接（供 /login 一鍵登入）
npm run mock:face

# 自訂人臉交接對象（例如：face_person_id=3 蔡仁懋）
node scripts/mock-hardware-push.js --face-handoff 3

# （選用）為三位真人組員灌入 7 天測試紀錄；測完後可用 mock:clean-members 清空
npm run mock:seed-7days
npm run mock:clean-members
```

### 4.3 自動化回歸測試（不修改真實資料庫，不消耗 Azure 額度）

```bash
cd backend
npm test
# 目前共 7 個測試檔、27 項測試：涵蓋 SQLite、認證隔離、臉部交接、時區統計、冪等防重、Azure Guardrail 與 SPA 託管
```

---

## 5. 樹莓派 5 部署與區網連線小提醒

1. **同一熱點／Wi-Fi**：讓樹莓派 5 與展示用筆電／手機連上**同一個手機熱點或區域網路**（若有連外網即可同時呼叫 Azure OpenAI；若完全無外網可將 `backend/.env` 的 `AI_FALLBACK_MODE` 設為 `true`）。
2. **取得連線網址**：啟動 `npm run deploy:single` 後，終端機可直接看到印出的 `[backend] LAN access (same Wi-Fi): http://192.168.x.x:3001`。
3. **手機跨裝置連入注意事項（Windows 開發時）**：若同一 Wi-Fi 的手機打不開 Windows 筆電的 `http://192.168.x.x:3001`，請檢查 Windows 防火牆是否允許 Node.js 或 TCP `3001` 埠連入，並確認 Wi-Fi 設定為「私人網路」。
4. **硬體 Python 對接**：`POST /api/water-records` 與 `POST /api/auth/face-handoff` 的完整規格與範例程式碼請見 [`../docs/api-contract.md`](../docs/api-contract.md#2-%E7%B5%A6%E7%A1%AC%E9%AB%94%E9%9F%8C%E9%AB%94%E5%A4%A5%E4%BC%B4raspberry_pi%E7%9A%84%E5%B0%8D%E6%8E%A5%E7%AB%AF%E9%BB%9E)。

---

## 6. 常見疑難排解（Troubleshooting）

| 現象 | 原因與解法 |
| --- | --- |
| 啟動報錯 `Cannot find module 'node:sqlite'` | Node.js 版本低於 `22.13.0`，請升級 Node.js。 |
| `POST /api/me/ai/*` 回傳 `503 AI_NOT_CONFIGURED` | 嚴格模式（`AI_FALLBACK_MODE=false`）下 `backend/.env` 尚未填齊 `AZURE_OPENAI_ENDPOINT`、`AZURE_OPENAI_API_KEY` 與 `AZURE_OPENAI_DEPLOYMENT`。 |
| 儀表板看不到剛剛測試的水量 | 1. 確認登入的是對應 `face_person_id` 的帳號（`demo` 帳號不會收到硬體事件）。<br>2. 確認儀表板右上 **「自動更新：開」**，或點擊「重新整理」。 |
| 想要清除三位組員先前的假資料重新從 0 開始 | 執行 `cd backend && npm run mock:clean-members`（只清 `mock-7d-%`，保留 `demo` 與其他紀錄）。 |
