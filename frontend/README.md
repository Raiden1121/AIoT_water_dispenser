# 小水滴（WaterDrop AIoT）React 前端說明文件

本目錄為「小水滴」智慧飲水機的 **React 19 Web 前端應用**，採用亮色貼紙拼貼風（Slush Sticker Design System，詳見 [DESIGN.md](./DESIGN.md)），並針對 **Raspberry Pi 5（ARM64）無外網 CDN 也能完整顯示** 與 **桌機／手機（390px）雙版面 RWD** 設計。

---

## 1. 技術棧與關鍵設計原則

- **核心框架**：React 19 + Vite 8 + React Router 7 + Tailwind CSS v4（`@tailwindcss/vite`）
- **視覺與字型（100% 本地離線打包）**：
  - 本地字型套件：`@fontsource/bowlby-one`、`@fontsource/inter`、`@fontsource/noto-sans-tc`
  - 圖表與圖示：`recharts`、`lucide-react`
  - SDGs 官方圖示：`src/assets/sdgs/` 本地靜態 PNG，完全不依賴任何外部 CDN
- **設計規範把關**：**Oxlint + Outtrue**（設定於 [`.oxlintrc.json`](./.oxlintrc.json)）
  - 所有基礎互動與容器元件統一由 `src/components/ui/` 提供（1px 純黑框 `border-carbon`、禁止 `box-shadow` 與 CSS 漸層、膠囊圓角按鈕）。
  - 頁面層禁止手刻原生 `<button>`、`<input>`，傳給 UI 基礎元件的 `className` 僅限排版／間距／寬高（layout-only）。
- **自動化測試**：Vitest + jsdom + `@testing-library/react` + `@testing-library/user-event`

---

## 2. 目錄結構導覽

```text
frontend/
├── DESIGN.md                        # 小水滴專屬 Slush 貼紙風格設計規範
├── README.md                        # 本說明文件
├── .oxlintrc.json                   # Oxlint + Outtrue 靜態檢查設定
├── vite.config.js                   # @ 別名與 /api -> 127.0.0.1:3001 開發代理
├── package.json
└── src/
    ├── index.css                    # @theme 色票、字型、圓角與滾動動畫樣式
    ├── main.jsx / App.jsx           # 路由設定（/, /login, /dashboard, /ai, /status）
    ├── assets/sdgs/                 # 本地裁切之 SDG 3 / 6 / 12 與 SDG Wheel 圖示
    ├── lib/
    │   ├── api.js                   # 同源 fetch 封裝與 ApiError（含 auth/profile/stats/records/ai/health）
    │   ├── auth-context.js / use-auth.js
    │   ├── chart-tokens.js          # Recharts 使用之品牌色碼常數
    │   ├── hydration.js             # mL 格式化、體重公式換算與停止原因中文標籤
    │   └── cn.js
    ├── components/
    │   ├── ui/                      # Outtrue 納管基礎元件（Button, Card, Badge, Input, Dialog）
    │   ├── layout/                  # Marquee 跑馬燈、膠囊 Navbar、Footer、AppShell
    │   ├── brand/                   # 同步樹莓派 LCD 的 WaterDropLogo、滾動波浪緞帶與 SDG 貼紙
    │   ├── auth/                    # AuthProvider 與未登入保護 ProtectedRoute
    │   ├── dashboard/               # ProfileModal 與 4 大儀表板視覺化模組
    │   └── ai/                      # AnalysisCard（MVP）與 ChatPanel（Guardrail 聊天室）
    ├── pages/
    │   ├── landing-page.jsx         # 公開首頁：三段式理念、運作流程與 SDGs
    │   ├── login-page.jsx           # 登入頁：帳密登入 + demo 快填 + 2 秒輪詢 Face ID 一鍵登入
    │   ├── dashboard-page.jsx       # 個人飲水儀表板 + 10 秒自動輪詢刷新 + MVP AI 分析卡
    │   ├── ai-advisor-page.jsx      # AI 飲水顧問頁 + 個人上下文 + Guardrail 聊天室
    │   └── status-page.jsx          # /status API 與系統健康檢查頁
    └── __tests__/                   # 8 個 Vitest + Testing Library 測試檔（共 31 項測試）
```

---

## 3. 五大頁面功能與使用說明

### 3.1 公開首頁 `/`（[landing-page.jsx](./src/pages/landing-page.jsx)）
- **Band 1（Sky Wash `#dceeff`）**：主視覺大標題、水滴 Logo 與藍色緞帶／三顆技術標籤膠囊，會隨頁面上下捲動呈現柔和波浪位移（停止捲動時靜止）。
- **Band 2（Paper White `#ffffff`）**：說明「小水滴」4 步驟運作流程（PIR 靠近喚醒 → YuNet+SFace 辨識 → E18／HC-SR04／YF-S401 防溢定量出水 → 數據分析與 Azure OpenAI 建議）。
- **Band 3（Concrete Gray `#cccccc`）**：對應聯合國 **SDG 3、SDG 6、SDG 12** 永續減塑目標。

### 3.2 登入頁 `/login`（[login-page.jsx](./src/pages/login-page.jsx)）
- **帳號密碼登入**：輸入帳號密碼登入（使用 `HttpOnly` Cookie 維持登入態，重整頁面不會登出）。
- **展示體驗帳號快填（正式版與開發版皆顯示）**：點擊 **`展示範例帳號 · demo（內建 7 天示範數據）`** 可一鍵填入 `demo / waterdrop123` 體驗完整圖表與 AI 功能；在開發模式（`npm run dev` 或 `VITE_SHOW_DEMO_ACCOUNTS=true`）會額外顯示 `rytsai`、`cychen`、`jmtsai` 快速填入按鈕方便實測。
- **FACE ID 快速登入卡片**：每 2 秒自動輪詢 `GET /api/auth/face-status`；當飲水機完成人臉辨識並推送交接後，筆電或同區網手機畫面會亮起紫底 **「以 ○○○ 身分一鍵登入」**（手機寬度下會自動置頂顯示），60 秒內點一下即登入。

### 3.3 個人飲水儀表板 `/dashboard`（[dashboard-page.jsx](./src/pages/dashboard-page.jsx)）
> 需登入才可進入；`rytsai / cychen / jmtsai` 與 `demo` 資料完全隔離。
- **頂部操作列**：
  - **重新整理**：手動立即重新抓取最新統計與明細。
  - **自動更新：開／關**（預設開啟）：每 **10 秒**於背景靜默輪詢最新數據，並顯示 `上次同步 HH:MM:SS`（分頁退到背景時自動暫停）；在樹莓派現場接完水後，筆電畫面免重整就會自動更新。
  - **編輯身體數值**：開啟 [`ProfileModal`](./src/components/dashboard/profile-modal.jsx)，修改身高（`80–250 cm`）、體重（`20–250 kg`，即時預覽 `體重 × 33 mL` 建議目標），或改設自訂目標（`500–6000 mL`）。
- **四大視覺化模組**：
  1. [`DailyProgressCard`](./src/components/dashboard/daily-progress-card.jsx)：台北時間今日總水量、達成率環形圖、單次平均取水量與估計再喝幾杯達標小結條。
  2. [`WeeklyTrendChart`](./src/components/dashboard/weekly-trend-chart.jsx)：近 7 天每日取水柱狀圖與個人目標虛線比較。
  3. [`TimeSlotChart`](./src/components/dashboard/time-slot-chart.jsx)：晨間／午後／傍晚／夜間四時段補水佔比與最常補水時段標記。
  4. [`RecordsTable`](./src/components/dashboard/records-table.jsx)：單次取水明細（桌機表格／手機卡片 RWD、停止原因中文徽章與分頁切換）。
- **MVP AI 個人飲水分析卡**：位於儀表板下方，按需點擊才呼叫 Azure OpenAI 產出個人報告，不會在進入頁面時自動消耗 API 額度。

### 3.4 AI 飲水顧問 `/ai`（[ai-advisor-page.jsx](./src/pages/ai-advisor-page.jsx)）
- 頂部顯示目前後端 Azure OpenAI 連線狀態徽章（`Azure OpenAI 已連線` / `離線規則備援模式` / `尚未設定 Azure 金鑰`）。
- **MVP 個人飲水分析卡（`AnalysisCard`）**：輸出重點標題、個人現況摘要、每日目標換算解說與 3 條個人化補水行動建議。
- **小水滴 AI 顧問聊天室（`ChatPanel`）**：
  - 提供 4 個快捷提問按鈕，並根據 AI 回覆動態更新後續追問建議；保留最近 10 則對話上下文進行多輪追問。
  - 觸發雙層 Guardrail（無關話題或系統規則覆寫嘗試）時，會顯示醒目的 **「Guardrail 主題保護已觸發」** 黃底卡片並禮貌引導回飲水議題。

### 3.5 系統狀態檢查 `/status`（[status-page.jsx](./src/pages/status-page.jsx)）
- 呼叫 `GET /api/health` 檢視後端服務、SQLite 連線、使用者數量、Azure OpenAI 是否已設定、`AI_FALLBACK_MODE` 與 `frontend/dist` 託管狀態（不消耗 Azure 額度）。

---

## 4. 安裝、開發與測試指令

> 前置條件：請先確認後端（Port `3001`）已完成初始化並啟動（詳見 [`../backend/README.md`](../backend/README.md)）。

```bash
# 1. 安裝相依套件
cd frontend
npm install

# 2. 啟動開發伺服器（http://localhost:5173，/api 自動代理至 http://127.0.0.1:3001）
npm run dev

# 3. 執行靜態檢查（Oxlint + Outtrue，需 0 errors, 0 warnings）
npm run lint

# 4. 執行前端自動化測試（Vitest + jsdom，不呼叫真實 Azure API）
npm test

# 5. 打包生產版靜態檔案至 frontend/dist（供後端單一服務或樹莓派託管）
npm run build
```

### 自動化測試覆蓋清單（共 8 個測試檔、31 項測試）

| 測試檔案 | 涵蓋範圍 |
| --- | --- |
| `src/__tests__/hydration.test.js` | `體重 × 33 mL` 計算、數字格式化與停止原因標籤 |
| `src/__tests__/cn.test.js` | Tailwind class 合併工具 |
| `src/__tests__/ui-primitives.test.jsx` | `Button`, `Card`, `Badge`, `Input`, `Dialog` 變體與鍵盤無障礙互動 |
| `src/__tests__/status-page.test.jsx` | `/status` 線上健康態與後端離線錯誤態 |
| `src/__tests__/landing-and-layout.test.jsx` | 首頁三段式內容、SDG 圖片、手機版導覽抽屜與滾動波浪動畫 |
| `src/__tests__/auth-and-profile.test.jsx` | 保護路由重導、`demo` 與組員快填、Face ID 交接登入、`ProfileModal` 驗證與登出 |
| `src/__tests__/dashboard-analytics.test.jsx` | 展示帳號 4 大視覺化圖表、分頁、手動刷新與真人帳號空狀態／錯誤重試 |
| `src/__tests__/ai-advisor.test.jsx` | MVP `AnalysisCard` 按需觸發與備援提示、10 秒自動輪詢開關、多輪聊天與 Guardrail 攔截 |
