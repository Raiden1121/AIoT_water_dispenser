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

目前只有人臉辨識工具可在 Mac 本機執行；整合系統尚無啟動指令。後續逐 Task 完成時，需更新對應模組說明並保留各階段驗收證據。
