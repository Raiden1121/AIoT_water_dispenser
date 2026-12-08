# 小水滴（WaterDrop AIoT）— Frontend Design System

> **Visual Reference:** Adapted from **Slush** (*inflatable sticker universe on pastel paper*) for the **「小水滴」AIoT 智慧飲水機** web application.
> **Theme:** Light mode only (high-contrast black ink on pastel paper).
> **Stack:** React 19 + Vite + Tailwind CSS v4 (`@theme` in `src/index.css`) + Oxlint / Outtrue (`src/components/ui`).

---

## 1. Design Philosophy

「小水滴」的前端延續貼紙本（Sticker-book）拼貼邏輯：
- **粉彩紙張畫布**：全寬色帶依序切換 `#dceeff`（Sky Wash）、`#ffffff`（Paper White）、`#cccccc`（Concrete Gray），**不用陰影、不用漸層**，純靠色塊與 `1px solid #000000` 手剪感黑框建立層次。
- **高飽和水滴與 SDGs 貼紙色盤**：六個高飽和品牌色共享為貼紙與圖表色盤（Electric Blue、Mint Pop、Lavender、Ember、Sunburst、Voltage Violet），每一畫面呈現豐富活潑的貼紙拼貼感，但不搶走行動按鈕（CTA）的視覺焦點。
- **雕塑感大標題 + 清晰中文資訊排版**：首頁英數標語採用極粗壓縮行高的大字級（line-height `0.80–0.85`）當作視覺焦點；中文字體與數據介面則以高可讀性、等寬數字（`tabular-nums`）呈現飲水量、達成率與 AI 分析。
- **極致圓潤與黑框手感**：導覽列、按鈕、標籤一律膠囊形（`9999px`），卡片一律大圓角（`20px–40px`），所有互動元件與卡片皆配有 `1px solid #000000` 邊框。

---

## 2. Design Tokens — Colors

所有顏色皆定義於 `frontend/src/index.css` 的 Tailwind v4 `@theme` 區塊，**嚴禁在 JSX 寫死十六進位色碼**（由 `outtrue` 的 `no-raw-values` 與 `known-tokens` 規則把關）。

| Name | Hex | Token | Role in 小水滴 |
| --- | --- | --- | --- |
| Carbon | `#000000` | `--color-carbon` | 主要文字、所有卡片／按鈕／貼紙的 `1px` 黑框、Primary CTA 填滿底色、頂部跑馬燈底色 |
| Paper White | `#ffffff` | `--color-paper-white` | 白色區塊背景、卡片表面、Secondary Outlined Button 底色、深色底上的文字 |
| Sky Wash | `#dceeff` | `--color-sky-wash` | 首頁 Hero 區塊與儀表板主畫布背景（淡藍粉彩底） |
| Concrete Gray | `#cccccc` | `--color-concrete-gray` | 次要區塊過場背景（例如 SDGs 理念區塊、頁尾過場色帶） |
| Soft Mist | `#e9e9e9` | `--color-soft-mist` | 輸入框次要底色、停用狀態（disabled）、表格偶數列微底色 |
| Electric Blue | `#4da2ff` | `--color-electric-blue` | 品牌代表色 — 3D 感藍色水波緞帶 SVG、水滴 Logo 裝飾、飲水進度主圖表色（**不用於主要 CTA 底色**） |
| Mint Pop | `#55db9c` | `--color-mint-pop` | 貼紙底色（SDG 6 淨水貼紙、目標達成標章、午後時段圖表色） |
| Lavender | `#e9ccff` | `--color-lavender` | AI 顧問卡片粉彩底色、標籤貼紙、柔和高亮區塊 |
| Ember | `#fb4903` | `--color-ember` | 熱門貼紙強調色（SDG 3 健康貼紙、夜間時段圖表色、重要提示徽章） |
| Sunburst | `#ffd731` | `--color-sunburst` | 亮黃貼紙（SDG 12 環保杯減塑貼紙、晨間時段圖表色；避免作為長文背景） |
| Voltage Violet | `#5c4ade` | `--color-voltage-violet` | 深紫重點貼紙卡片（AI 分析亮點卡、臉部辨識狀態卡、傍晚時段圖表色，配白字） |

---

## 3. Design Tokens — Typography (Open-Source & Raspberry Pi Friendly)

原參考範本的 `Lateral` 與 `Aeonik Pro` 為商業授權字型，且缺少繁體中文支援；本專案全面採用免費開源字型並於本機打包（`@fontsource` 或本機靜態字型），確保**樹莓派 5 教室區網離線展示**依然美觀穩定：

| Role | Font Family Stack | Token | Weights | Notes |
| --- | --- | --- | --- | --- |
| **Display（英文雕塑大字）** | `'Bowlby One'`, `'Antonio'`, sans-serif | `--font-display` | `400` / `800` | 用於首頁超大視覺字標（如 `SMALL DROP`、`AIOT WATER`），行高壓縮至 `0.80–0.85` |
| **UI & 中文正文** | `'Inter'`, `'Noto Sans TC'`, system-ui, sans-serif | `--font-sans` | `500`, `700`, `800` | 所有繁體中文標題、導覽、按鈕、卡片內文與 AI 分析報告；按鈕與標籤字距 `+0.03em` |
| **Numeric（數據與 mL）** | `'Inter'`, ui-monospace, monospace | `--font-sans` + `tabular-nums` | `700`, `800` | 飲水量（`1,850 mL`）、百分比（`82%`）、時間戳記統一使用等寬數字避免跳動 |

### Type Scale

| Role | Size | Line Height | Weight | Usage |
| --- | --- | --- | --- | --- |
| `caption` | `12px` | `1.5` | `500` / `700` | 跑馬燈文字、圖表軸標籤、時間戳記 |
| `body` | `14px–16px` | `1.5` | `500` | 一般內文、表格明細、AI 對話氣泡 |
| `subheading` | `20px–24px` | `1.25` | `700` | 卡片標題、SDGs 標題、副標語 |
| `heading-sm` | `30px–36px` | `1.1` | `800` | 頁面主標題（儀表板、AI 顧問頁、登入頁） |
| `heading` | `48px–64px` | `1.0` | `800` | 首頁中文大標題、數據大數字 |
| `display` | `clamp(4rem, 12vw, 11rem)` | `0.82` | `800` | 首頁全寬雕塑感英文主標題（自適應手機與桌機） |

---

## 4. Spacing, Radii & Layout

- **Base unit:** `4px`（全面使用 Tailwind 標準間距 `p-4`, `p-6`, `gap-3`, `gap-6`, `py-12`，禁止硬編碼如 `mt-[16px]`）
- **Page max-width:** `1440px`（`max-w-[1440px]` 對應 token 或 `max-w-7xl` / `max-w-screen-2xl`，不小於 `1280px` 以保留大標題與緞帶呼吸空間）
- **Section rhythm:** 區塊間距 `48px`（`py-12`～`py-16`），卡片內距 `24px`（`p-6`）
- **Border Radius（硬性規範）**：
  - 導覽膠囊、按鈕、徽章標籤：`9999px`（`rounded-full`）
  - 一般卡片、輸入框、貼紙：`20px`（`rounded-card`）
  - 強調型大卡片（Hero 卡片、AI 診斷卡、登入框）：`30px`～`40px`（`rounded-card-lg` / `rounded-card-xl`）
  - **嚴禁卡片圓角小於 `16px`，嚴禁按鈕圓角不是膠囊形。**

---

## 5. Core UI Primitives (`frontend/src/components/ui/`)

以下元件為 `outtrue` 納管之 Design System Primitives，頁面層（`src/pages/`）**必須透過 props 與 variants 呼叫**，不可在頁面寫原生 `<button>` / `<input>`，也不可用 `className` 覆寫元件本身的顏色、圓角或邊框：

1. **`Button` (`ui/button.jsx`)**
   - `variant="primary"`（**唯一高優先 CTA**）：`bg-carbon text-paper-white border border-carbon rounded-full font-bold tracking-wide`
   - `variant="secondary"`（次要按鈕／Ghost）：`bg-paper-white text-carbon border border-carbon rounded-full font-bold tracking-wide`
   - `variant="ghost"`（輕量操作）：`bg-soft-mist text-carbon border border-carbon rounded-full font-bold`
   - `size="sm" | "md" | "lg" | "icon"`（純圖示按鈕強制帶 `aria-label`）
2. **`Card` (`ui/card.jsx`)**
   - `surface="white" | "sky" | "lavender" | "violet" | "mint" | "sunburst" | "gray"`
   - `radius="md" (20px) | "lg" (30px) | "xl" (40px)`
   - 統一具備 `border border-carbon`，**無 `shadow-*`、無漸層**。
3. **`Badge` / `Sticker` (`ui/badge.jsx`)**
   - 六色共享貼紙徽章，支援 `tone="blue" | "mint" | "lavender" | "ember" | "sunburst" | "violet" | "carbon" | "white"` 與選配微傾角度（`tilt="none" | "left" | "right"`），帶 `border border-carbon`。
4. **`Input` (`ui/input.jsx`)**
   - 膠囊或 `20px` 圓角白底黑框輸入框，focus 狀態以明確高對比外框呈現，支援標籤與錯誤訊息顯示。
5. **`Marquee` (`layout/marquee.jsx`)**
   - 全寬純黑底（`bg-carbon text-paper-white`）、上下 `1px` 黑框、無縫水平滾動文字帶。
6. **`Navbar` (`layout/navbar.jsx`)**
   - 左側圓形黑框「小水滴」Logo Mark、中間膠囊導覽列（首頁 / 我的儀表板 / AI 顧問）、右側 Primary Filled CTA（登入／使用者名稱＋登出）。

---

## 6. Data Visualization & Dashboard Rules

為讓飲水量分析圖表與 Slush 貼紙風格高度統一：
- **圖表容器**：皆置於 `Card`（`border-carbon`、大圓角、無陰影）內，右上角搭配 1 個 `Badge` 標示統計週期（如 `近 7 天`、`Asia/Taipei`）。
- **圖表配色對應**：
  - 今日達成環形進度：`Electric Blue (#4da2ff)` 填滿進度 + `Soft Mist (#e9e9e9)` 未達區間 + `1px Carbon` 描邊。
  - 近 7 天飲水趨勢圖：達標日用 `Mint Pop (#55db9c)`、未達標日用 `Electric Blue (#4da2ff)`，每日建議目標以 `Carbon (#000000)` 虛線標示。
  - 一日補水時段分佈（4 時段）：晨間 `Sunburst (#ffd731)`、午後 `Mint Pop (#55db9c)`、傍晚 `Electric Blue (#4da2ff)`、夜間 `Voltage Violet (#5c4ade)`。
- **文案精準性**：頁面數據清楚標示單位 `mL`，並於說明註記數據來自飲水機水流量計之取水量紀錄，搭配身高體重換算個人建議飲水目標。

---

## 7. Do's and Don'ts (Hard Rules)

### Do
- 全面使用 `1px solid #000000`（`border border-carbon`）描邊於卡片、按鈕、輸入框與貼紙。
- 畫面中組合使用多色貼紙（Electric Blue、Mint Pop、Lavender、Ember、Sunburst、Voltage Violet），營造輕快活潑的拼貼視覺。
- 首頁維持三段全寬色帶輪替（`#dceeff` → `#ffffff` → `#cccccc`），並搭配純 SVG 藍色水波緞帶與小水滴 / SDGs 3、6、12 漂浮貼紙。
- 所有 UI 基礎元件一律放進 `src/components/ui/` 並通過 `npm run lint`（Oxlint + Outtrue）檢查。

### Don't
- **禁止使用 `box-shadow`**（包含 Tailwind `shadow-sm` / `shadow-md` / `shadow-lg`）。
- **禁止使用任何 CSS 漸層（`bg-gradient-*` / `linear-gradient`）**，維持純色平塗貼紙紙感。
- **禁止使用 Electric Blue (`#4da2ff`) 當作主要 CTA 按鈕底色**；主要 CTA 一律黑底白字（Carbon）或白底黑字（Paper White）。
- **禁止在卡片使用小於 `16px` 的圓角**，也禁止按鈕不是膠囊形（`rounded-full`）。
- **禁止在頁面端直接寫硬編碼數值（如 `mt-[16px]`、`text-[#000]`）或 inline `style` 固定色碼**。

---

## 8. Tailwind v4 `@theme` Configuration (`frontend/src/index.css`)

```css
@import "tailwindcss";

@theme {
  /* Colors */
  --color-carbon: #000000;
  --color-paper-white: #ffffff;
  --color-sky-wash: #dceeff;
  --color-concrete-gray: #cccccc;
  --color-soft-mist: #e9e9e9;
  --color-electric-blue: #4da2ff;
  --color-mint-pop: #55db9c;
  --color-lavender: #e9ccff;
  --color-ember: #fb4903;
  --color-sunburst: #ffd731;
  --color-voltage-violet: #5c4ade;

  /* Typography */
  --font-display: 'Bowlby One', 'Antonio', 'Noto Sans TC', ui-sans-serif, system-ui, sans-serif;
  --font-sans: 'Inter', 'Noto Sans TC', ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;

  /* Border Radius */
  --radius-sticker: 16px;
  --radius-card: 20px;
  --radius-card-lg: 30px;
  --radius-card-xl: 40px;
  --radius-pill: 9999px;
}
```
