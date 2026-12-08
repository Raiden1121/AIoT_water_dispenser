# Pi 5 MB102 接線圖 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 交付一張清楚標示 Pi 5、MB102 孔位、LCD、PIR 與 US-100/Y401 接法，並預留 YF-S401／HW-307 擴充位置的離線 HTML 圖。

**Architecture:** 單檔 HTML 內嵌 SVG/CSS 和少量互動 JavaScript，接線資料只定義一次，再產生圖上標籤與下方接點表。LCD 五條 SPI／控制訊號直連 Pi；供電、PIR 和 US-100 走 MB102 上半段，沿用現有 LCD／PIR GPIO。流量計與繼電器為分開標示的候選擴充區，不冒充目前可上電的接線。

**Tech Stack:** HTML、SVG、CSS、Vanilla JavaScript；瀏覽器目視檢查與靜態 DOM 檢查。

**Spec:** `docs/superpowers/specs/2026-12-07-pi-breadboard-wiring-diagram-design.md`

## Global Constraints

- 不修改任何 Pi Python 程式、GPIO 編號、boot overlay 或現有 LCD/PIR 實體設備。
- 使用者正反面照片確認 US-100/Y401；照片中背面跳帽看似插著，圖要指示斷電後拔除才按 TRIG/ECHO 接線。
- MB102 只使用第 1–30 排與上半段電源軌；左紅 3V3、右紅 5V，兩者絕不相連。電源軌是否中段斷開須實物核對。
- PIR OUT 電位未量測，圖上 GPIO27 路徑必須顯示「量測 ≤3.3V 後最後接入」。
- LCD 直連：CS Pin24/GPIO8、RESET Pin18/GPIO24、DC Pin22/GPIO25、MOSI Pin19/GPIO10、SCK Pin23/GPIO11；LCD VCC/LED 左 3V3 軌、GND 左 GND 軌。
- PIR：VCC 右 5V 軌第 5 孔、GND 右 GND 軌第 6 孔、OUT E13↔A13↔Pin13/GPIO27。
- US-100：VCC 左 3V3 軌第 9 孔、第一 GND 左 GND 軌第 10 孔、TRIG/TX E16↔A16↔Pin11/GPIO17、ECHO/RX E17↔A17↔Pin15/GPIO22；第二 GND 留空。
- YF-S401 僅規劃：紅線到右 5V 第 9 孔、黑線到右 GND 第 10 孔，黃線 E20 經 10 kΩ R1（D20↔D24）、10 kΩ R2（C24↔左 GND 第 24 孔）後由 A24→Pin29/GPIO5；實物與分壓輸出測量後才能接 GPIO。
- HW-307／FL-3FF-S-Z 僅保留 Pin31/GPIO6 與 A28/E28；三針標示、輸入相容性、失電狀態、泵獨立供電與保護未核對，圖中不可畫成已接線。
- 對接頭端、Pi 實體 Pin、BCM GPIO、麵包板孔位都用文字標籤，不單靠線色。

## Review Focus

- Pi Pin 17 的 3V3 與 GPIO17/Pin 11 容易混淆：圖、表都要明確區分。
- US-100 跳帽若保留會改成 UART：圖的 TRIG/ECHO 接線步驟不可省略拔帽條件。
- MB102 A–E 同排導通、F–J 同排導通、中央斷開；訊號兩端要同在 A–E 排。
- 電源軌的 3V3/5V 絕不可用線段畫成相通，亦不得把泵接在麵包板上。
- 窄螢幕或列印時不得裁掉 Pi pin 編號、孔位或線段；可水平捲動圖區但文字表要可讀。
- YF-S401 的 5V 脈波不可直連 Pi；兩個 10 kΩ 電阻須串在 D20–D24 並由 C24 到左 GND 軌，GPIO 連 A24，不能把 R2 誤接到 5V。
- 繼電器本體 `5VDC`／`10A` 印字不能當作板上 `IN` 線序、3.3V 控制相容或泵啟動電流通過的證據。

---

### Task 1: 繪製接線資料與 HTML 圖

**Files:**
- Create: `docs/diagrams/pi5-breadboard-lcd-pir-us100.html`

**Interfaces:**
- Produces: 含 Pi 40-pin、MB102 前 30 排、LCD、PIR、US-100、流量計候選分壓與繼電器保留位置的離線 HTML。

- [x] **Step 1: 建立接點資料** — 在單一 HTML 內以明確 ID 記錄 spec 的電源／訊號 net，含 Pi 實體 Pin、BCM、MB102 A/E 座標、模組孔位和現有／候選／保留狀態。
- [x] **Step 2: 建立 SVG 圖** — 實際畫出 Pi 40-pin（Pin1 記號）、MB102 的 A–E／F–J 排與左右電源軌及模組外形；按模組切換彩線，LCD 五條直連繞過麵包板。逐線表保留為輔助，每張實體圖的線端點與文字可見。
- [x] **Step 3: 增加閱讀輔助** — 接點表、分階段搬線順序、US-100 跳帽與 PIR 電位警示、各模組聚焦檢視；另區畫 YF-S401 分壓與 HW-307 保留位置、泵獨立電源路徑。

### Task 2: 靜態與視覺驗證

**Files:**
- Verify: `docs/diagrams/pi5-breadboard-lcd-pir-us100.html`

- [x] **Step 1: 靜態核對** — 檢查所有 spec 中的 Pi pin／BCM／MB102 孔位在 HTML 內且不重複錯配，3V3 與 5V 軌不相通，R1/R2 拓撲正確，繼電器不被畫為已連接，`git diff --check` 通過。
- [x] **Step 2: 桌面／手機視覺檢查** — 在瀏覽器開啟 HTML，截圖全圖與分組圖，核對無線路被元件、標籤或其他線遮住；窄螢幕可捲動看全圖。
- [x] **Step 3: 交付** — 回報 HTML 絕對路徑、混合接法、US-100 跳帽、PIR 電壓、YF-S401 實物量測與 HW-307 模組輸入仍待確認；不把圖宣稱為真機電氣驗收。

### Task 3: 逐線聚焦（使用者看圖後補充）

**Files:**
- Modify: `docs/diagrams/pi5-breadboard-lcd-pir-us100.html`

- [x] **Step 1: 選線介面** — 每個模組分頁的線可由圖上線段或接線名稱選取，選中線加粗置頂、其餘線淡化，顯示兩端的 Pi 腳位／MB102 孔位／模組接頭；「顯示全部」還原。R1／R2 可選，繼電器保留頁不產生假接線。
- [x] **Step 2: 可操作性** — 接線名稱在窄螢幕換行，線段提供較寬點擊區並支援鍵盤 Enter／空白鍵；切換模組時重設選取。
- [x] **Step 3: 驗證** — 靜態檢查 HTML／JavaScript，瀏覽器點選文字與實際線段、切換模組、重設顯示、查看窄螢幕與主控台錯誤。
