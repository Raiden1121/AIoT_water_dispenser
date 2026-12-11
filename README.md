# 小水滴 WaterDrop AIoT 智慧飲水機

小水滴是結合 Raspberry Pi 邊緣人臉辨識、取水量紀錄與個人化網頁的智慧飲水機專案。使用者可透過網站查看自己的取水紀錄、每日目標及趨勢，並使用飲水顧問取得補水參考建議。專案同時探索以自備杯取代一次性瓶裝水的校園應用。



![小水滴網站首頁](docs/screenshots/home.png)

## 專案功能

| 範圍 | 已有功能 | 使用入口 |
| --- | --- | --- |
| 網站首頁 | 專案理念、運作流程與 SDG 3／6／12 說明 | `/` |
| 帳號登入 | 帳密登入、展示帳號快填；Pi HTTPS 部署提供瀏覽器鏡頭辨識登入介面 | `/login` |
| 個人儀表板 | 今日取水量與目標、近 7 天趨勢、時段分布、取水明細、身體數值與目標設定；可手動或每 10 秒自動更新 | `/dashboard` |
| 飲水顧問 | 按需產生個人分析、飲水主題對話與主題限制；可設定 Azure OpenAI 或明確啟用離線規則備援 | `/ai` |
| 系統狀態 | 檢查後端、SQLite 及 Azure 設定狀態 | `/status` |
| Pi 辨識與顯示 | YuNet／SFace 辨識、PIR 喚醒、SPI LCD 顯示與 YF-S401 流量估算；一般取水模式可排入紀錄待送佇列 | [`raspberry_pi/recognition/`](raspberry_pi/recognition/README.md) |

網站的「飲水量」是以取水紀錄或流量計估算值呈現，**不等於實際喝下的水量**。`demo` 的 7 天紀錄是展示資料，與三位組員帳號及硬體事件分開儲存。水泵控制仍屬獨立工作，不能由上述網頁畫面推論已完成自動出水或安全停泵。

## 網頁畫面與操作

以下為 **2026-12-10 本機單一服務**、1440 px 桌面版的實際截圖。登入後的畫面使用獨立暫存 SQLite 和 `demo` 展示資料；AI 顧問以 `AI_FALLBACK_MODE=true` 顯示**離線規則**結果，沒有呼叫 Azure OpenAI。數值與時間會隨日期和資料更新。

### 首頁 `/`

首頁介紹辨識、取水紀錄、補水分析與永續目標；圖中的硬體流程是專案設計說明。畫面見上方首頁截圖。

### 登入 `/login`

可用帳密登入，或點選展示帳號快填後登入。鏡頭辨識登入需在已信任憑證的 Pi HTTPS 網址與實際裝置上使用；此截圖沒有驗證鏡頭辨識。

![登入頁：帳密、鏡頭登入入口及展示帳號](docs/screenshots/login.png)

### 個人儀表板 `/dashboard`

展示帳號可檢視今日目標進度、近 7 天圖表、四時段分布與分頁紀錄；上方提供重新整理、自動更新及身體數值設定。

![儀表板：展示帳號的圖表與取水紀錄](docs/screenshots/dashboard.png)

### 飲水顧問 `/ai`

可按需產生個人分析，並使用快捷提問或自行輸入飲水問題。下圖的分析與對話均標示為**離線規則備援**，不是 Azure OpenAI 回應。

![飲水顧問：離線規則分析與對話示範](docs/screenshots/ai-advisor.png)

### 系統狀態 `/status`

顯示後端與 SQLite 的本機連線狀態，以及 Azure OpenAI 是否設定；健康檢查不會實際呼叫 Azure。

![系統狀態：本機後端與資料庫健康檢查](docs/screenshots/status.png)

頁面細節、響應式版面與前端開發說明見 [`frontend/README.md`](frontend/README.md)。

## 硬體元件與成品照片

### 實際成品

以下是小水滴飲水機的實際組裝照片。正面可見上方攝影機、中央 LCD、下方 PIR 感測器，以及放置水杯的取水空間；第一張為待機畫面，第二張為 LCD 顯示網站 QR Code 的畫面。照片呈現外觀與顯示狀態，不代表已驗證出水或自動停泵。

| 待機畫面 | 網站 QR Code 畫面 |
| --- | --- |
| <img src="docs/hardware-images/IMG_0575.jpeg" alt="小水滴飲水機實際成品正面照，LCD 顯示待機畫面" width="320"> | <img src="docs/hardware-images/IMG_0576.jpeg" alt="小水滴飲水機實際成品正面照，LCD 顯示網站 QR Code" width="320"> |

### 元件示意照片

以下是從 Wikimedia Commons 取得的**元件示意照片**，用來介紹專案涉及的硬體；它們不是本專案實際採用器材或完成品的照片。照片中的螢幕、水泵和繼電器尤其是**不同型號**，不能依照片推定接線、供電或安全規格。實際器材與待核對項目見[硬體清單](docs/hardware.md)。照片採用 Commons 提供的縮圖，未另外裁切或改色。

| 專案元件／用途 | 網路示意照片 | 照片來源與授權 |
| --- | --- | --- |
| Raspberry Pi 5：邊緣辨識與資料處理 | <img src="docs/hardware-images/raspberry-pi-5.jpg" alt="Raspberry Pi 5 示意照片" width="220"> | [RetroEditor／Wikimedia Commons](https://commons.wikimedia.org/wiki/File:Raspberry_Pi_5_Computer.jpg) · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) |
| USB 攝影機：擷取辨識影像；照片型號未核對 | <img src="docs/hardware-images/usb-webcam.jpg" alt="USB 攝影機示意照片" width="220"> | [WrS.tm.pl／Wikimedia Commons](https://commons.wikimedia.org/wiki/File:USB_webcam_for_PC.jpg) · [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/) |
| 2.8 吋 SPI TFT：顯示辨識狀態；照片為其他 PiTFT 板型 | <img src="docs/hardware-images/spi-tft-example.jpg" alt="其他板型的 SPI TFT 顯示器示意照片" width="220"> | [Gareth Halfacree／Wikimedia Commons](https://commons.wikimedia.org/wiki/File:Adafruit_PiTFT_-_Front_%2814488806740%29.jpg) · [CC BY-SA 2.0](https://creativecommons.org/licenses/by-sa/2.0/) |
| PIR：偵測接近並喚醒辨識；照片型號未核對 | <img src="docs/hardware-images/pir-example.jpg" alt="PIR 人體感測器示意照片" width="220"> | [Sjilla／Wikimedia Commons](https://commons.wikimedia.org/wiki/File:PIR_motion_sensor_for_Arduino_oblique_view.jpg) · [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) |
| HC-SR04：超音波距離量測 | <img src="docs/hardware-images/hc-sr04.jpg" alt="HC-SR04 超音波感測器示意照片" width="220"> | [Suyash Dwivedi／Wikimedia Commons](https://commons.wikimedia.org/wiki/File:HC_SR04_Ultrasonic_Module.jpg) · [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) |
| 5V USB 潛水泵：出水；照片為其他 3–6V DC 裸線式水泵 | <img src="docs/hardware-images/mini-pump-example.png" alt="其他型號的小型潛水泵示意照片" width="220"> | [Luiz Augusto Souza de Mesquita／Wikimedia Commons](https://commons.wikimedia.org/wiki/File:Mini_Bomba_d%27%C3%81gua_Submers%C3%ADvel.png) · [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/) |
| 繼電器：泵電源控制；照片為其他 SRD-05VDC-SL-C 模組 | <img src="docs/hardware-images/relay-example.jpg" alt="其他型號的單路繼電器示意照片" width="220"> | [Suyash Dwivedi／Wikimedia Commons](https://commons.wikimedia.org/wiki/File:SRD-05VDC-SL-C_5V_one-channel_relay_module.jpg) · [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) |

其他未列照片的元件（例如 YF-S401 流量計）仍以[硬體清單](docs/hardware.md)及實物標示為準。

## 系統組成

```text
frontend/                  React 19 + Vite 網站與圖表
backend/                   Express 5 API、node:sqlite、認證與 AI 服務
raspberry_pi/recognition/  Pi 相機辨識、PIR、LCD、流量估算與紀錄待送
raspberry_pi/control/      獨立的控制狀態機與 Mock Hardware
raspberry_pi/api/          Python FastAPI 與資料庫實作
web/                       FastAPI 使用的本機頁面模板
deploy/pi/                 Pi 網站、鏡頭登入與 Caddy HTTPS 部署設定
docs/                      架構、API 契約、硬體、安全與校正文件
```

本 README 的網頁截圖與快速啟動指令對應 `frontend/` + `backend/`。`web/` + `raspberry_pi/api/` 是另一組 FastAPI 頁面與 API 實作，兩組程式的資料庫及啟動方式不同；請依各目錄文件操作。Pi 辨識程序不直接控制水泵。完整模組邊界見 [系統架構](docs/architecture.md) 與 [API 契約](docs/api-contract.md)。

## 本機快速啟動

需求：Node.js **22.13.0 以上**、npm。下列指令從專案根目錄執行；不需接上 Pi 或水泵。

```bash
npm --prefix backend ci
npm --prefix frontend ci
cp backend/.env.example backend/.env
```

編輯 `backend/.env`：本機展示可將 `AI_FALLBACK_MODE=true`，以離線規則體驗分析與對話；若要使用 Azure OpenAI，填入範本中的 Azure 設定並維持 `AI_FALLBACK_MODE=false`。正式部署時應更換範本中的 `SESSION_SECRET`、`DEVICE_API_TOKEN` 與預設帳號密碼，並妥善保管 `.env`。

```bash
npm --prefix backend run seed
npm --prefix backend run deploy:single
```

開啟 `http://localhost:3001`，至 `/login` 點選 `demo` 快填並登入。Seed 的展示帳號預設為 `demo / waterdrop123`；此帳號只供本機／課堂展示。`deploy:single` 會重新打包前端，並由同一個 Node.js 服務提供網站與 API。若要分開熱更新開發，參考 [前端](frontend/README.md)與[後端](backend/README.md)說明。

Pi 同網路裝置使用鏡頭登入時，須先按 [Pi HTTPS 部署說明](deploy/pi/README.md)設定 Caddy、確認當下 Pi IP，並在使用裝置信任其 CA 憑證。不要直接把本機 `:3001` 的 HTTP 網址當作手機鏡頭登入網址。

## 驗證與目前限制

```bash
npm --prefix frontend run lint
npm --prefix frontend test
npm --prefix frontend run build
npm --prefix backend test
```

- 網站截圖及本機測試只能驗證軟體介面與示範資料流程；手機鏡頭登入、真實 Azure 回應、Pi 上的最新部署版本仍需各自驗收。
- Pi 流量計的 mL 使用暫定校正係數；量杯誤差、感測器訊號電位與 PIR 穩定性仍需依實體證據確認。
- 泵電源、獨立停泵保護、杯位／水位感測與帶水故障測試尚未完成整合驗收。執行實體測試前請先依 [安全關卡](docs/safety-gates.md) 與 [校正紀錄](docs/calibration.md) 確認條件。

專案進度與驗證邊界見 [開發路線](docs/roadmap.md)；Pi 操作細節見 [辨識模組說明](raspberry_pi/recognition/README.md)。

## 專案團隊

國立中央大學資訊管理學系「物聯網實務應用」期末專案。

| 班級 | 組員 | 學號 |
| --- | --- | --- |
| 資管三B | 蔡瑞陽 | 113403537 |
| 資管三A | 陳俊岳 | 112102526 |
| 資管三A | 蔡仁懋 | 113403023 |
