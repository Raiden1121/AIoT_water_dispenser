# AIoT 智慧飲水機

物聯網實務應用期末專案：以 Raspberry Pi 5、USB Camera、人臉辨識、杯位與水位感測、取水紀錄及網頁查詢，完成可在現場展示的智慧飲水機。

| 班級 | 組員 | 學號 |
| --- | --- | --- |
| 資管三B | 蔡瑞陽 | 113403537 |
| 資管三A | 陳俊岳 | 112102526 |
| 資管三A | 蔡仁懋 | 113403023 |

## 現行設計入口

現行需求、軟體與硬體邊界，以 [2026-11-21 總實作計畫](docs/superpowers/plans/2026-11-21-aiot-water-dispenser-implementation.md) 為準；每個 Phase 的獨立工作項目、檔案、測試和完成標準見 [開發路線與進度](docs/roadmap.md)。[2026-11-03 舊設計](docs/superpowers/specs/2026-11-03-water-dispenser-design.md) 僅供歷史追溯，不是現行規格。

## 專案現況

目前已有 YuNet + SFace 人臉辨識原型，可註冊照片、辨識單張照片及使用 Mac 相機即時辨識；尚未接入飲水控制。其餘飲水事件資料庫、控制狀態機、FastAPI、網頁與 Pi 服務尚無可執行實作。實物到貨、Pi 部署、GPIO 和帶水安全均未驗收。

| 功能範圍 | 程式狀態 | MacBook 驗證 | Raspberry Pi 5 驗證 | 帶水驗收 |
| --- | --- | --- | --- | --- |
| YuNet + SFace 人臉辨識 | 初步原型存在：照片註冊、單張及即時辨識；使用既有私有人臉 SQLite | 2026-11-21 盤點的 8 項 `unittest` 通過；Mac 即時相機成功為使用者先前回報，本次盤點未重測 | 尚未驗證 | 不適用 |
| 穩定 `user_id` 與出水身分判定 | 尚未開始；沒有 `people.id` 到應用使用者的整合 | 尚未驗證 | 尚未驗證 | 不適用 |
| 飲水事件 SQLite、FastAPI 與網頁 | 尚未開始；`raspberry_pi/api/`、`web/` 目前只有說明文件 | 尚未驗證 | 尚未驗證 | 不適用 |
| Mock／GPIO 控制、感測器與 LCD | 尚未開始；`raspberry_pi/control/` 目前只有說明文件，沒有可執行控制程式 | 尚未驗證 | 尚未驗證 | 尚未驗證 |
| 全系統整合與安全停泵 | 尚未開始；辨識、資料、控制與顯示尚未串接 | 尚未驗證 | 尚未驗證 | 尚未驗證 |

以上把程式存在、本機測試、Pi 實測和帶水測試分開列示；其中一種驗證不能代替其他項目。既有人臉資料庫與照片含私人資料，測試註冊或遷移時只能使用暫存資料，不能改寫私有資料。

## 預定 Demo 行為

1. PIR 感測到有人靠近後喚醒辨識程序；以 YuNet + SFace 識別使用者。
2. 只有單一、已註冊且啟用的人員，搭配固定杯架中的指定杯、有效水位及正常安全裝置，才允許開始出水。
3. Unknown、多人、過期辨識、停用帳號或任何必要感測器故障均禁止啟泵或觸發停泵。出水期間固定本次 `user_id`。
4. 控制狀態機經由硬體介面控制泵與感測器；水位到線正常停泵，移杯、無流量、超時、流量上限或異常會提前停泵。
5. 停泵後以同一事件識別碼寫入一次取水紀錄；SPI LCD 顯示辨識、杯位、水位、出水量與故障，網頁提供登入者個人紀錄及管理員查詢。

泵的電源開關須預設斷開，並由獨立硬體逾時監督與實體停泵開關切斷。程式的 `finally` 或 GPIO 設定不能取代硬體保護。設備型號、供電、訊號電位、腳位、校正值及安全切斷延遲尚待實物驗證；未通過無水假負載安全關卡前不得帶水測試。

## 硬體清單與未知項目

使用者於 2026-11-24 回報目前持有 Raspberry Pi 5 8GB、USB Camera、E18-D80NK、2.8 吋 SPI LCD TFT、YF-S401、水管 1 m ×3、HC-SR04、PIR、5V USB 沉水泵及 FL-3FF-S-Z 完整繼電器模組。持有清單已登錄，但這不代表已完成實物檢視或電氣驗證；供電／啟動電流、感測器輸出電位、LCD 控制晶片與接腳、GPIO 配置、繼電器模組負載適用性及獨立停泵保護仍待確認。完整紀錄見 [硬體實物盤點](docs/hardware.md)；接腳與訊號矩陣見 [接線盤點表](docs/wiring.md)；後續檢查順序與量測表見 [安全關卡](docs/safety-gates.md) 與 [校正程序](docs/calibration-protocol.md)。目前沒有實體安全關卡或校正通過紀錄。整體設計與任務順序見 [總實作計畫](docs/superpowers/plans/2026-11-21-aiot-water-dispenser-implementation.md) 和 [Phase 0 硬體盤點任務](docs/superpowers/plans/2026-11-21-00-foundation.md)。

## 文件與模組

| 文件 | 用途 |
| --- | --- |
| [系統架構](docs/architecture.md) | 現況、程序邊界、資料流及安全控制 |
| [硬體實物盤點](docs/hardware.md) | 最新需求清單、待確認規格與待補購項目 |
| [接線與 GPIO 盤點](docs/wiring.md) | 未確認接線的訊號矩陣、量測欄位與衝突檢查 |
| [安全關卡](docs/safety-gates.md) | 電氣、無水假負載及受監督帶水放行流程；目前均未實測 |
| [校正程序](docs/calibration-protocol.md) | E18、PIR、HC-SR04、YF-S401 與停水安全餘量的量測步驟和空表 |
| [開發路線與進度](docs/roadmap.md) | 9 個 Phase、29 個 Task 的狀態與阻塞 |
| [總實作計畫](docs/superpowers/plans/2026-11-21-aiot-water-dispenser-implementation.md) | 現行需求、架構、硬體、資料契約與全程驗收 |
| [人臉辨識工具](raspberry_pi/recognition/README.md) | 現有 YuNet + SFace 原型的操作與限制 |
| [控制模組](raspberry_pi/control/README.md) | 規劃中的狀態機與硬體控制邊界 |
| [資料與 API](raspberry_pi/api/README.md) | 規劃中的使用者、事件資料與 API |
| [網站](web/README.md) | 規劃中的個人取水紀錄頁面 |
| [軟體前端（React）](frontend/README.md) | React 19 + Slush 貼紙風格介面、5 大頁面功能與 RWD／Outtrue 開發說明 |
| [軟體後端（Node.js）](backend/README.md) | Node.js + `node:sqlite` + Azure OpenAI 後端建置、Seed 與樹莓派部署指南 |
| [軟體 API 契約規格書](docs/api-contract.md) | 13 支 REST API 完整規格與給硬體夥伴的 Python 串接範例 |
| [軟體分批實作計畫](docs/software-implementation-plan.md) | 5 大 Batch（11 子批次）架構、三層測試與打勾驗收紀錄 |
| [視覺設計規範](frontend/DESIGN.md) | 「小水滴」專屬亮色粉彩與 Slush 貼紙風設計系統 |

目前只有人臉辨識工具可在 Mac 本機執行；整合系統尚無啟動指令。後續逐 Task 完成時，需更新對應模組說明並保留各階段驗收證據。

---

## 軟體系統（React 前端 ＋ Node.js 後端 ＋ Azure OpenAI）

本專案已另外在 `frontend/`、`backend/` 與 `docs/` 完成可獨立運行並直接部署於 **Raspberry Pi 5（ARM64 Linux）** 的 Web 軟體系統，與上表硬體目錄維持**嚴格解耦**（不改動 `raspberry_pi/`、`config/`、`web/`、`tests/`），僅透過本機 HTTP REST API（見 [docs/api-contract.md](docs/api-contract.md)）對接。

### 1. 全新下載者：從零建置並啟動前後端（5 步驟）

> 即使電腦或樹莓派上尚未安裝硬體感測器，也可以透過以下步驟完成資料庫與展示帳號建置，立即體驗所有圖表、Mock 出水與 AI 顧問功能。

#### Step 1：安裝 Node.js（必須 `>= 22.13.0`）
本專案使用 Node.js 內建 `node:sqlite` 與純 JS `bcryptjs`，Windows 與 Raspberry Pi 5 ARM64 皆**免 C++ 編譯**。
```bash
node -v   # 確認輸出為 v22.13.0 以上
```

#### Step 2：安裝後端與前端相依套件
```bash
cd backend
npm install

cd ../frontend
npm install
```

#### Step 3：建立 `backend/.env` 環境設定檔
複製範本為實際設定檔（不會被 Git 追蹤）：
- **macOS / Linux / Raspberry Pi**：`cp backend/.env.example backend/.env`
- **Windows PowerShell**：`Copy-Item backend\.env.example backend\.env`

打開 `backend/.env` 設定 Azure OpenAI（任選一種方式）：
- **正式／連接真實 Azure AI**：填入你的 `AZURE_OPENAI_ENDPOINT`、`AZURE_OPENAI_API_KEY`、`AZURE_OPENAI_DEPLOYMENT`、`AZURE_OPENAI_API_VERSION`，維持 `AI_FALLBACK_MODE=false`。
- **尚無 Azure 金鑰（先離線試跑體驗）**：保留空白並將 `AI_FALLBACK_MODE=true`，即可使用「離線規則備援」體驗分析與 Guardrail 對話 UI（畫面上會明確標示為離線規則回應）。

#### Step 4：初始化 SQLite 資料庫與基本帳號資料
```bash
cd backend
npm run seed
```
指令會自動建立 `backend/data/water_app.sqlite3` 並寫入 4 組預設帳號（開發預設密碼皆為 `waterdrop123`）：

| 帳號 (`username`) | 顯示姓名 | `face_person_id` | 數據說明 |
| --- | --- | --- | --- |
| `demo` | 展示範例帳號 | `NULL` | **內建滾動 7 天示範數據**（不會被硬體事件寫入） |
| `rytsai` | 蔡瑞陽 | `1` | 僅接收真實飲水機／Mock 推播事件 |
| `cychen` | 陳俊岳 | `7` | 僅接收真實飲水機／Mock 推播事件 |
| `jmtsai` | 蔡仁懋 | `3` | 僅接收真實飲水機／Mock 推播事件 |

#### Step 5：啟動網站與後端服務（二選一）
- **模式 A：本機單一服務開發模式（只需開一個終端機）**
  ```bash
  cd backend
  npm run deploy:single
  ```
  自動打包 `frontend/dist` 並啟動 `http://localhost:3001`。Pi 同 Wi-Fi 鏡頭登入須依 [`deploy/pi/README.md`](deploy/pi/README.md) 使用可信任的 HTTPS；單純 HTTP 區網網址不能開啟瀏覽器即時鏡頭。
- **模式 B：前後端分離開發熱更新模式（開兩個終端機）**
  ```bash
  # 終端機 1（後端 Port 3001）
  cd backend && npm run dev

  # 終端機 2（前端 Port 5173，已內建 /api proxy）
  cd frontend && npm run dev
  ```
  接著打開瀏覽器進入 `http://localhost:5173`。

---

### 2. 快速體驗流程（含 Mock 出水與手機鏡頭登入）

1. **登入體驗展示數據**：前往 `/login`，點擊 **`展示範例帳號 · demo（內建 7 天示範數據）`** 一鍵填入帳號密碼登入，即可於 `/dashboard` 看到完整 7 天趨勢與 4 時段圖表。
2. **實測即時倒水＋10 秒自動刷新**：先以真人組員帳號（如 `rytsai` / `waterdrop123`）登入 `/dashboard`，確認右上 **「自動更新：開」**，接著在終端機執行：
   ```bash
   cd backend
   npm run mock:dispense   # 推送 250 mL 給 face_person_id=1（蔡瑞陽）
   ```
   10 秒內網頁圖表、今日達成率與取水明細便會自動跳新資料，無需手動重整。
   真機流量模式會在最後脈波後等待 20 秒，再排入後端紀錄；網站接著依自動更新週期顯示。
3. **手機／電腦鏡頭辨識登入**：先依 [`deploy/pi/README.md`](deploy/pi/README.md) 設定 Pi 本機 HTTPS 並在裝置信任 CA 公開根憑證。以 `https://<樹莓派IP>/login` 開啟前鏡頭；YuNet／SFace 連續兩張影格辨識到同一位組員後，該瀏覽器自動登入。

---

### 3. 實作計畫各階段功能與使用總覽（Batch 1A ～ Batch 5B）

完整規劃與打勾明細見 [`docs/software-implementation-plan.md`](docs/software-implementation-plan.md)：

| 階段 | 核心實作內容 | 使用者／組員如何操作與驗證 |
| --- | --- | --- |
| **Batch 1A** | 建立 `frontend/` Design System `@theme`、本地離線 `@fontsource/*` 字型、Oxlint + Outtrue 設定與五大 UI 基礎元件（`Button`, `Card`, `Badge`, `Input`, `Dialog`）。 | 全站維持 1px 純黑框、無陰影無漸層、高圓角膠囊貼紙視覺，且離線無 CDN 也能正常渲染。 |
| **Batch 1B** | 實作黑底跑馬燈 `Marquee`、響應式 `Navbar`、`Footer`、同步樹莓派 LCD 的水滴 Logo、三段式「小水滴 × SDGs」公開首頁與 `/status` 狀態頁。 | 打開 `/` 體驗滾動波浪動畫、瀏覽 4 步驟運作流程與 SDG 3/6/12 介紹；打開 `/status` 檢視後端與 Azure 設定健康狀態。 |
| **Batch 2A** | 建立 `backend/` ESM 骨架、Node.js 內建 `node:sqlite` 資料層、`schema.sql`（`users`, `water_records`, `face_handoffs`）與冪等 `seed.js`。 | 執行 `cd backend && npm run seed` 即可一鍵初始化本機資料庫與 4 組帳號，Windows 與 Pi 5 皆零編譯依賴。 |
| **Batch 2B** | 實作 HMAC-SHA256 `HttpOnly` Cookie 認證、本人權限隔離、`PATCH /api/me/profile`，以及手機鏡頭專屬的 `face-scan` 登入介面。 | 確保三位組員彼此數據完全隔離，每支瀏覽器只接收自己的辨識登入結果。 |
| **Batch 2C** | 實作 `POST /api/water-records`（`X-Device-Token` 保護、`session_id` 冪等防重、409 衝突保護）、`Asia/Taipei` 統計服務、`GET /api/me/water-records` 分頁與 Mock 腳本。 | 硬體組重試發送同筆 `session_id` 不會重複加總；開發測試可使用 `mock:dispense`、`mock:face` 與 `mock:clean-members`。 |
| **Batch 3A** | 實作前端 API Client、保護路由、`LoginPage`（帳密登入 + `demo` 快填 + 2 秒輪詢 Face ID 一鍵登入）與 `ProfileModal`（即時預覽 `體重 × 33 mL`）。 | 登入後點儀表板「編輯身體數值」即可即時試算並儲存個人身高、體重或自訂每日目標。 |
| **Batch 3B** | 安裝 `recharts`，完成 4 大視覺化模組（今日達成率環圖、近 7 天趨勢柱狀圖含目標虛線、早午晚夜 4 時段佔比圖、取水明細列表與分頁），並導入 `demo` 與真人雙軌隔離。 | 登入 `demo` 查看完整圖表；登入真人帳號則從乾淨的 0 筆起跳等待真實飲水機寫入。 |
| **Batch 4A** | 建立後端 `azure-openai-service.js` 與 `POST /api/me/ai/analyze`、`/chat`，實作嚴格模式預設開啟與雙層 Guardrail（防 Prompt Injection 與偏題攔截）。 | 僅將本人統計送給 Azure OpenAI，對作業、投資、政治等無關提問回傳禮貌婉拒與引導。 |
| **Batch 4B** | 實作前端 `AnalysisCard`（按需產出 MVP 個人報告）與 `/ai` 完整頁面（`ChatPanel` 多輪聊天、快捷提問與 Guardrail 提示），並在 `/dashboard` 加入 10 秒自動輪詢開關。 | 在儀表板點擊「產生個人飲水分析」，或前往 `/ai` 與小水滴顧問進行多輪補水問答。 |
| **Batch 5A** | 後端支援生產模式靜態託管 `../frontend/dist`、Express 5 SPA fallback、啟動印出區網 IP 與跨平台腳本 `npm run start:single` / `deploy:single`。 | 只要啟動單一後端服務開 `http://localhost:3001`，重整 `/dashboard` 或 `/ai` 皆不 404，同 Wi-Fi 手機也能連入。 |
| **Batch 5B** | 補齊 `frontend/README.md`、完善 `backend/README.md`、產出給夥伴用的 `docs/api-contract.md` 並更新本總覽指南。 | 新成員下載此 repo 後可照步驟從零建置資料庫、體驗功能並完成軟硬體 API 對接。 |

---

### 4. 前後端完整自動化測試指令

```bash
# 驗證後端（7 個測試檔、27 項測試：使用 :memory: DB 與 Fake AI，不改真實資料庫且不花 Azure 額度）
cd backend
npm test

# 驗證前端（Oxlint + Outtrue 靜態規範檢查 + 8 個測試檔 31 項測試 + Vite 正式打包）
cd frontend
npm run lint
npm test
npm run build
```
